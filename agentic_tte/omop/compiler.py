"""Criteria-to-SQL compiler: a reviewed protocol -> OMOP CDM v5.4 SQL (PLAN.md §2, §15).

Deterministic: no LLM writes SQL. The inputs are the protocol (criteria atoms), the reviewed
concept sets (``ConceptSetBook.gate_sets()``) and a ``CompileSpec`` that a reviewer fills in
for what the protocol names but cannot itself ground: the time-zero event and other named
anchor events ("hospital admission"), each as a concept set.

Two queries come out:
- ``cohort_sql``: one row per person with an index event: ``t0``, one boolean column per
  compiled criterion (``c_I1``, ``c_E2``, ...) and ``eligible``. The attrition table is built
  from these columns.
- ``frame_sql``: the analysis frame for eligible persons, with the columns the statistics take:
  confounders, ``treated``, ``treat_start`` (days), ``time`` (days), ``event`` and
  ``end_reason``. On the synthetic cohort it reproduces ``synth.omop.ANALYSIS_SQL``.

Semantics (every one is listed in the compile report):
- **No look-ahead.** Eligibility reads only records at or before time zero. A criterion that
  needs records after time zero is not compiled: time zero is then wrong for that criterion.
- **Time zero / randomization / enrollment / baseline** all mean the index time ``t0``.
- A record "at the time of" an anchor means recorded at or before it. Without a temporal
  constraint, any record up to time zero counts (history).
- Measurements: "at the time of" and unconstrained use the latest value within
  ``measurement_lookback`` before the anchor; windowed relations accept any value in the window.
  A missing value means the criterion is not met. Thresholds per mm3 are compared with values
  recorded in thousands per microlitre, and creatinine thresholds in µmol/L with values in
  mg/dL (``UNIT_CONVERSIONS``); the data's unit is the unit concept or, without one, the
  recorded unit text. Other units are not converted.
- The frame: against a placebo, usual-care or no-treatment comparator, the comparator is no
  initiation. Against an active comparator, patients who start either strategy within the
  grace period are assigned to the one they start first and followed from that start (a
  new-user, active-comparator design); those who start neither, or both at once, are left out.
- Records with a date but no datetime are placed at midnight.
- A criterion compiles fully or not at all: if any atom cannot be compiled, the criterion is
  reported as not compiled with its reasons and left out of ``eligible`` (or raises in strict
  mode). Nothing is dropped silently.
- Observation periods are dates: follow-up ends at the end of the last observed day, so
  censoring is resolved to one day.

compiler-v2 (SCORING item 39; ``CompileSpec.version = "v2"``, v1 unchanged):
- **A1 ratios.** A measurement named as a ratio of two ("PaO2 / FiO2") with no set of its own
  compiles from ``CompileSpec.ratios``: each numerator record divided by the nearest preceding
  denominator record within ``RATIO_WINDOW`` (both before time zero, as any eligibility record);
  a numerator with no such denominator gives no value. A denominator that is a fraction but
  recorded as a percentage (above 1) is divided by 100.
- **A2 "at least k of n".** A criterion whose text asks for k (2 or more) of a list compiles as a
  count: k of its atoms (atom logic "any"), or k of the concepts of its single "any" atom. When
  the text names n and the draft lists a different number of items, the count is not applied
  and the criterion compiles as in v1, with a warning.
- **A3 composite outcomes** compile through ``CompileSpec.outcome`` (first of its events, death
  if a component); data-v3 fills it only when every component has a concept set.
- **B2 severity covariates** (``CompileSpec.severity``, ``omop.severity``): the frame adds the
  standard set at time zero, and ``tv_sql`` gives the time-varying ones through the grace period
  (one row per record: ``person_id``, ``time`` in days from time zero, the item's column), for
  B1's censoring weights only.

The SQL is DuckDB's dialect; other engines go through SQLGlot later (PLAN.md §5).
"""

from __future__ import annotations

import re
from typing import Literal

from pydantic import BaseModel, Field

from agentic_tte.omop.gate import concept_key
from agentic_tte.omop.severity import (
    ELECTIVE,
    LOOKBACK_HOURS,
    TIME_VARYING,
    SeveritySet,
    organ_failure_sql,
    sofa_sql,
)
from agentic_tte.protocol.models import (
    Comparator,
    ConceptRef,
    Criterion,
    CriterionAtom,
    Domain,
    Duration,
    MappingStatus,
    TargetTrialProtocol,
    TemporalRelation,
    ValueConstraint,
)

_SECONDS = {"minute": 60, "hour": 3600, "day": 86400, "week": 7 * 86400,
            "month": 30.44 * 86400, "year": 365.25 * 86400}  # fmt: skip

# Visits: hospital admissions (visit_occurrence) and the stays within them (visit_detail: ICU,
# wards) are one Visit domain, so "ICU admission" (32037, recorded in visit_detail) can be time
# zero, an anchor or a criterion. The union keeps visit_occurrence's column names.
VISITS = ("(SELECT person_id, visit_concept_id, visit_start_datetime, visit_start_date "
          "FROM visit_occurrence UNION ALL "
          "SELECT person_id, visit_detail_concept_id, visit_detail_start_datetime, "
          "visit_detail_start_date FROM visit_detail)")  # fmt: skip

# table, concept column, datetime column, date column
EVENT_TABLE = {
    Domain.CONDITION: ("condition_occurrence", "condition_concept_id",
                       "condition_start_datetime", "condition_start_date"),
    Domain.DRUG: ("drug_exposure", "drug_concept_id",
                  "drug_exposure_start_datetime", "drug_exposure_start_date"),
    Domain.MEASUREMENT: ("measurement", "measurement_concept_id",
                         "measurement_datetime", "measurement_date"),
    Domain.PROCEDURE: ("procedure_occurrence", "procedure_concept_id",
                       "procedure_datetime", "procedure_date"),
    Domain.OBSERVATION: ("observation", "observation_concept_id",
                         "observation_datetime", "observation_date"),
    Domain.DEVICE: ("device_exposure", "device_concept_id",
                    "device_exposure_start_datetime", "device_exposure_start_date"),
    Domain.VISIT: (VISITS, "visit_concept_id", "visit_start_datetime", "visit_start_date"),
}  # fmt: skip

T0_ALIASES = {"time zero", "time 0", "randomization", "randomisation", "enrollment",
              "enrolment", "baseline", "study entry", "inclusion", "index"}  # fmt: skip
FEMALE, MALE = 8532, 8507
_DEATH_WORDS = ("mortality", "death", "deaths", "survival", "died", "dying")
# compiler-v2 / data-v3 (SCORING item 39): two more words for death
_DEATH_WORDS_V2 = (*_DEATH_WORDS, "deceased", "dead")
# Words that qualify a mortality outcome without adding another event to it.
_DEATH_QUALIFIERS = {"in", "hospital", "all", "cause", "day", "days", "month", "months", "year",
                     "years", "week", "weeks", "rate", "rates", "risk", "incidence", "or",
                     "and", "at", "of", "the", "by", "to", "within", "from", "overall", "icu",
                     "time", "any", "total", "crude", "proportion", "after", "post",
                     "following", "randomisation", "randomization", "inclusion", "enrollment",
                     "enrolment", "admission", "discharge", "causes", "reduction", "number",
                     "d", "j"}  # fmt: skip
# "... of ARDS patients": the population a mortality outcome is measured in, not another event.
_POPULATION = re.compile(r"\b(?:of|in|among) (?:[a-z0-9]+ ){1,3}?(?:patients|participants|"
                         r"subjects)\b")
_DAY = re.compile(r"^[dj]\d+$")  # d90, j28
_PLACEBO = ("placebo", "sham", "vehicle", "usual care", "standard care", "standard of care",
            "no treatment", "no intervention", "best supportive care")  # fmt: skip
_CHANGE = re.compile(r"\b(increase|increased|rise|rising|elevation|decrease|decreased|drop|fall|"
                     r"change|from baseline|relative to|fold|doubling)\b", re.I)


def _death_only(name: str, v2: bool = False) -> bool:
    """True for "28-day mortality", "In-hospital or 28-day mortality rate"; False for
    composites such as "Rehospitalization for heart failure and all-cause mortality".
    ``v2`` (item 39) also reads "deceased" and "dead" as death, and keeps a death word that
    the population phrase would remove ("number of deceased participants")."""
    death = _DEATH_WORDS_V2 if v2 else _DEATH_WORDS
    words = _norm(name).split()
    if not any(w in death for w in words):
        return False
    if v2:
        words = [w for w in _POPULATION.sub(lambda m: " " + " ".join(
            x for x in m.group(0).split() if x in death) + " ", " ".join(words)).split()]
    else:
        words = _POPULATION.sub(" ", " ".join(words)).split()
    if not any(w in death for w in words):
        return False
    rest = [w for w in words if w not in death and w not in _DEATH_QUALIFIERS
            and not w.isdigit() and not _DAY.match(w)]  # fmt: skip
    return not rest


def _is_placebo(name: str) -> bool:
    n = _norm(name)
    return any(p in n for p in _PLACEBO)


class CompileError(ValueError):
    pass


class EventDef(BaseModel):
    """A named event as a concept set: time zero, or an anchor such as "hospital admission"."""

    domain: Domain
    concept_ids: list[int]
    occurrence: Literal["first", "last"] = "first"  # anchors: last occurrence up to t0
    note: str | None = None
    # A measurement that meets a threshold ("PaO2/FiO2 < 150"): time_zero_after events only.
    value: ValueConstraint | None = None


class OutcomeSpec(BaseModel):
    """The primary outcome as a reviewer defines it: the first of these events after time
    zero, and death if ``death`` (a composite such as "rehospitalization or death")."""

    events: list[EventDef] = Field(default_factory=list)
    death: bool = True
    # compiler-v2 (item 39): organ failure, the first time any SOFA organ score reaches this
    # threshold after time zero (needs ``CompileSpec.severity``)
    sofa_organ: int | None = None
    note: str | None = None


RATIO_WINDOW = Duration(amount=4, unit="hour")  # A1: the denominator precedes the numerator
_NUMBER = {"two": 2, "three": 3, "four": 4, "five": 5, "six": 6}
_K_OF_N = re.compile(r"\b(?:at least |a minimum of |>= ?|≥ ?)?(\d+|two|three|four|five|six)"
                     r"(?: or more)? (?:of|out of)(?: the)?(?: (\d+|two|three|four|five|six))?\b",
                     re.I)
_RATIO = re.compile(r"^\s*(.+?)\s*(?:/|:|\bto\b)\s*(.+?)\s*(?:\bratio\b|\bindex\b)?\s*$", re.I)


def k_of_n(text: str) -> tuple[int, int | None] | None:
    """(k, n) for "at least 2 of the following", "2 of the 4 signs"; None for k < 2."""
    m = _K_OF_N.search(text or "")
    if not m or not re.search(r"at least|minimum|>=|≥|out of| the\b", m.group(0), re.I):
        return None  # "stage 3 of AKI" is not a count
    k = int(_NUMBER.get(m.group(1).lower(), m.group(1)))
    n = m.group(2)
    return (k, int(_NUMBER.get(n.lower(), n)) if n else None) if k >= 2 else None


def split_ratio(name: str) -> tuple[str, str] | None:
    """("PaO2", "FiO2") for "PaO2 / FiO2", "PaO2/FiO2 ratio", "PaO2 to FiO2 ratio"; else None."""
    if not re.search(r"/|:|\bratio\b", name or "", re.I):
        return None
    m = _RATIO.match(name)
    if not m or not m.group(1).strip() or not m.group(2).strip():
        return None
    return m.group(1).strip(), m.group(2).strip()


class RatioDef(BaseModel):
    """A1: the two measurements a ratio criterion divides (data-v3 or a reviewer fills it)."""

    numerator: list[int]
    denominator: list[int]
    denominator_percent: bool = False  # a fraction recorded as a percentage: divide by 100 if > 1
    note: str | None = None


class CompileSpec(BaseModel):
    """What a reviewer supplies besides the protocol and the concept sets."""

    time_zero: EventDef
    # Time zero is when all of these have happened too: each one's first record from
    # ``measurement_lookback`` before the time-zero event to ``time_zero_window`` after it.
    # A person without one of them has no time zero. (The autonomous rule, SCORING.md item 34:
    # ICU admission, then the time-stamped inclusion events.)
    time_zero_after: list[EventDef] = Field(default_factory=list)
    time_zero_window: Duration = Field(default_factory=lambda: Duration(amount=72, unit="hour"))
    anchors: dict[str, EventDef] = Field(default_factory=dict)
    concept_sets: dict[str, list[int]] = Field(default_factory=dict)
    descendants: bool = True  # expand concept sets through concept_ancestor
    measurement_lookback: Duration = Field(
        default_factory=lambda: Duration(amount=24, unit="hour"))
    strict: bool = False  # raise if a clinical criterion cannot be compiled
    outcome: OutcomeSpec | None = None  # reviewed outcome definition (composites)
    version: Literal["v1", "v2"] = "v1"  # compiler-v2 (SCORING item 39)
    ratios: dict[str, RatioDef] = Field(default_factory=dict)  # A1, by concept-set key
    severity: SeveritySet | None = None  # B2 (v2 only): the standard severity covariates


class CompiledCriterion(BaseModel):
    id: str
    kind: Literal["inclusion", "exclusion"]
    text: str
    status: Literal["compiled", "not_compiled", "not_emulable"]
    column: str | None = None
    predicate: str | None = None
    description: list[str] = Field(default_factory=list)
    reasons: list[str] = Field(default_factory=list)  # why it was not compiled
    warnings: list[str] = Field(default_factory=list)


class CompiledCohort(BaseModel):
    protocol_id: str
    protocol_version: int
    protocol_hash: str
    dialect: str = "duckdb"
    spec: CompileSpec
    criteria: list[CompiledCriterion]
    frame_columns: list[str] = Field(default_factory=list)
    frame_notes: list[str] = Field(default_factory=list)
    assumptions: list[str] = Field(default_factory=list)
    ctes: str  # idx, base, flags, cohort: shared by both queries and the attrition counts
    cohort_sql: str
    frame_sql: str | None = None
    tv_sql: str | None = None  # B2/B1: severity through the grace period (weights only)
    tv_columns: list[str] = Field(default_factory=list)
    horizon_days: float | None = None
    # "no_initiation" (the comparator is placebo, usual care or nothing) or
    # "active_comparator" (follow-up from the first strategy started within the grace period)
    design: Literal["no_initiation", "active_comparator"] | None = None

    @property
    def not_compiled(self) -> list[CompiledCriterion]:
        return [c for c in self.criteria if c.status == "not_compiled"]

    def to_markdown(self) -> str:
        n = {s: sum(c.status == s for c in self.criteria)
             for s in ("compiled", "not_compiled", "not_emulable")}  # fmt: skip
        lines = [f"# Compiled cohort: {self.protocol_id} (protocol v{self.protocol_version})", "",
                 f"Protocol hash `{self.protocol_hash[:12]}`; dialect {self.dialect}. "
                 f"{n['compiled']} criteria compiled, {n['not_compiled']} not compiled, "
                 f"{n['not_emulable']} not emulable.", "",
                 "| Criterion | Status | Compiled as | Reasons and warnings |",
                 "|---|---|---|---|"]  # fmt: skip
        for c in self.criteria:
            how = "<br>".join(c.description) or "–"
            notes = "<br>".join([f"**{r}**" for r in c.reasons] + c.warnings) or "–"
            lines.append(f"| {c.id} ({c.kind}): {c.text[:70]} | {c.status} | {how} | {notes} |")
        if self.frame_notes:
            lines += ["", "## Analysis frame", ""] + [f"- {x}" for x in self.frame_notes]
        lines += ["", "## Assumptions", ""] + [f"- {a}" for a in self.assumptions]
        return "\n".join(lines) + "\n"


# --- SQL building blocks -----------------------------------------------------------------------


def _norm(s: str) -> str:
    return " ".join(re.sub(r"[^a-z0-9]+", " ", s.lower().replace("_", " ")).split())


def _interval(d: Duration | float) -> str:
    seconds = d if isinstance(d, (int, float)) else d.amount * _SECONDS[d.unit]
    return f"INTERVAL '{round(seconds)} seconds'"


def _ids(ids: list[int]) -> str:
    return ", ".join(str(int(i)) for i in sorted(set(ids)))


def _in_set(col: str, ids: list[int], descendants: bool) -> str:
    if not descendants:
        return f"{col} IN ({_ids(ids)})"
    return (f"({col} IN ({_ids(ids)}) OR {col} IN (SELECT descendant_concept_id "
            f"FROM concept_ancestor WHERE ancestor_concept_id IN ({_ids(ids)})))")


def _time(alias: str, domain: Domain) -> str:
    _, _, dt, d = EVENT_TABLE[domain]
    return f"coalesce({alias}.{dt}, CAST({alias}.{d} AS TIMESTAMP))"


def _days(a: str, b: str) -> str:
    return f"date_diff('second', {a}, {b}) / 86400.0"


def _all_of(times: list[str]) -> str:
    """The latest of several times, or NULL if any is missing. (DuckDB's greatest() skips
    NULLs: "all components started" must not mean "any component started".)"""
    if len(times) == 1:
        return times[0]
    inf = "CAST('infinity' AS TIMESTAMP)"
    g = f"greatest({', '.join(f'coalesce({t}, {inf})' for t in times)})"
    return f"(CASE WHEN isfinite({g}) THEN {g} END)"


def _column(name: str) -> str:
    c = re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_")
    return c if c and not c[0].isdigit() else f"v_{c}"


# Unit conversion for measurement thresholds (SCORING.md Phase 3 items 33, 34): a criterion's
# unit (as drafted), and for a molar unit the analyte -> the factor that turns a value recorded
# in a data unit (the unit concept's name, lower case) into the criterion's unit. Only
# conversions fixed by definition or by the analyte's molar mass (creatinine, 113.12 g/mol:
# 1 mg/dL = 88.4 µmol/L); any other unit is read as it is, with a warning.
_PER_MM3 = re.compile(r"^(?:cells? ?)?(?:per|/) ?(?:mm3|mm\^3|mm³|cubic millimet(?:er|re)s?|"
                      r"(?:µ|u|micro)l(?:iter|itre)?)$")
_UMOL_L = re.compile(r"^(?:µ|μ|u|micro)mol(?:e|es)? ?(?:/|per) ?l(?:iter|itre)?$")
UNIT_CONVERSIONS: list[tuple[re.Pattern, re.Pattern | None, dict[str, float]]] = [
    (_PER_MM3, None, {"thousand per microliter": 1000.0, "thousand per cubic millimeter": 1000.0,
                      "billion per liter": 1000.0, "10*3/ul": 1000.0, "10^3/ul": 1000.0,
                      "k/ul": 1000.0, "per microliter": 1.0, "per cubic millimeter": 1.0}),
    (_UMOL_L, re.compile(r"creatinin", re.I),
     {"milligram per deciliter": 88.4, "mg/dl": 88.4, "micromole per liter": 1.0,
      "umol/l": 1.0}),
]  # fmt: skip


def unit_factors(unit: str | None, analyte: str = "") -> dict[str, float] | None:
    """Data unit name -> factor into the criterion's ``unit``, or None (no conversion known).
    ``analyte`` (the measurement's name) selects analyte-specific conversions."""
    u = " ".join((unit or "").lower().split())
    for pattern, which, factors in UNIT_CONVERSIONS:
        if pattern.match(u) and (which is None or which.search(analyte or "")):
            return factors
    return None


def _converted(expr: str, factors: dict[str, float]) -> str:
    """The value in the criterion's unit. The data's unit is the unit concept's name or, with
    no unit concept, the recorded unit text (``unit_source_value``: the MIMIC-IV OMOP build has
    no unit concepts and keeps MIMIC's own units there, such as K/uL and mg/dL)."""
    cases = " ".join(f"WHEN '{name}' THEN {expr} * {f:g}" for name, f in factors.items())
    unit = "lower(trim(coalesce(u.concept_name, r.unit_source_value)))"
    return f"(CASE {unit} {cases} ELSE {expr} END)"


def _value_sql(expr: str, v) -> str:
    if v.comparator == Comparator.BETWEEN:
        if v.value is None or v.upper is None:  # SCORING item 41, F2: never guess a bound
            raise _Skip("a range with one bound missing")
        return f"{expr} BETWEEN {float(v.value)} AND {float(v.upper)}"
    if v.value is None and v.upper is None:
        raise _Skip("a value with no bound")
    return f"{expr} {v.comparator} {float(v.value if v.value is not None else v.upper)}"


def _bound(v) -> str:
    """The value condition as text (as before), with the bound the SQL uses when only the
    upper one is given (item 41, F2)."""
    return f"{v.comparator} {v.value if v.value is not None else v.upper:g}"


class _Skip(Exception):
    pass


class _Ctx:
    def __init__(self, protocol: TargetTrialProtocol, spec: CompileSpec):
        self.protocol, self.spec = protocol, spec
        tz = protocol.time_zero.anchor_event if protocol.time_zero else None
        self.t0_names = T0_ALIASES | ({_norm(tz)} if tz else set())
        self.anchors = {_norm(k): v for k, v in spec.anchors.items()}
        self.sev_alias: dict[str, str] = {}  # severity item -> the protocol column it merged into

    def ids_for(self, key: str, ref: ConceptRef) -> list[int] | None:
        ids = self.spec.concept_sets.get(key)
        if ids:
            return ids
        return [ref.omop_concept_id] if ref.omop_concept_id else None

    def anchor(self, name: str) -> tuple[str, bool]:
        """SQL for the anchor time and whether it is time zero."""
        n = _norm(name)
        if n in self.t0_names or n.replace(" ", "_") == "time_zero":
            return "b.t0", True
        ev = self.anchors.get(n)
        if ev is None:
            raise _Skip(f"anchor '{name}' is not defined in the compile spec")
        table, col, _, _ = EVENT_TABLE[Domain(ev.domain)]
        agg = "min" if ev.occurrence == "first" else "max"
        t = _time("a", Domain(ev.domain))
        return (f"(SELECT {agg}({t}) FROM {table} a WHERE a.person_id = b.person_id AND "
                f"{_in_set(f'a.{col}', ev.concept_ids, self.spec.descendants)} "
                f"AND {t} <= b.t0)"), False  # fmt: skip


# --- atoms -------------------------------------------------------------------------------------


def _demographic(atom: CriterionAtom, ref: ConceptRef, warnings: list[str]) -> tuple[str, str]:
    name = _norm(ref.name)
    v = atom.value
    if name == "age":
        if v is None or v.comparator == Comparator.PRESENT:
            raise _Skip("age without a numeric bound")
        unit = (v.unit or "").lower().rstrip("s")
        if unit in ("", "year", "yr", "y"):
            if not unit:
                warnings.append("age bound has no unit: read as years")
            return _value_sql("b.age", v), f"age at time zero {_bound(v)} years"
        if unit == "month":
            return _value_sql("(b.age * 12)", v), f"age at time zero in months {v.comparator}"
        raise _Skip(f"age unit '{v.unit}' not supported")
    sex = None
    if name in ("female", "women", "woman"):
        sex = FEMALE
    elif name in ("male", "men", "man"):
        sex = MALE
    elif name in ("sex", "gender") and v is not None and v.text:
        t = _norm(v.text)
        sex = FEMALE if t in ("female", "women", "woman", "f") else \
            MALE if t in ("male", "men", "man", "m") else None  # fmt: skip
    if sex is None:
        raise _Skip(f"demographic '{ref.name}' has no person-table equivalent the compiler knows")
    return f"b.gender_concept_id = {sex}", f"person.gender_concept_id = {sex}"


def design_problem(crit: Criterion, atom: CriterionAtom, anchor_is_t0: bool = True) -> str | None:
    """Why the compiler cannot compile this atom whatever its concepts are (a design problem,
    fixed at design review), or None. Shared by the compiler and the design-review helpers."""
    if not atom.concepts:
        return "atom has no concept"
    domains = {c.domain for c in atom.concepts}
    v = atom.value
    if v is not None and len(domains) > 1:
        return ("value constraint on concepts of several domains "
                f"({', '.join(sorted(domains))}): split the atom")  # fmt: skip
    dom = Domain(next(iter(domains)))
    if v is not None and dom == Domain.MEASUREMENT and (
            (v.unit or "").strip().lower() in ("%", "percent") or _CHANGE.search(crit.text)):
        return ("the criterion describes a change from a baseline value, not a level; "
                "relative changes are not supported yet")  # fmt: skip
    if v is not None and v.comparator == Comparator.PRESENT and dom != Domain.DEMOGRAPHIC:
        return f"qualitative value '{v.text or 'present'}' is not compilable"
    if v is not None and dom not in (Domain.MEASUREMENT, Domain.DEMOGRAPHIC):
        return (f"value constraint '{v.text or v.comparator}' on a {dom} concept "
                "(a count or a duration) is not supported yet")
    t = atom.temporal
    rel = TemporalRelation(t.relation) if t else None
    if rel == TemporalRelation.CUMULATIVE_DURATION:
        return "cumulative duration is not supported yet"
    if anchor_is_t0 and rel in (TemporalRelation.X_AFTER_Y, TemporalRelation.X_WITHIN_T_AFTER_Y):
        return "needs records after time zero (look-ahead); redefine time zero"
    return None


_ALWAYS_BY_T0 = (None, TemporalRelation.X_AT_Y, TemporalRelation.X_WITHIN_T_BEFORE_Y)


def _is_index_event(ctx: _Ctx, crit: Criterion, atom: CriterionAtom, ref: ConceptRef,
                    ids: list[int]) -> bool:  # fmt: skip
    """compiler-v2 (item 39): an exclusion atom met by every patient by construction: a
    record of the time-zero event itself, read up to time zero (no window that ends before it,
    no value), and decisive for the atom (alone, or one of an 'any' list)."""
    spec, t = ctx.spec, atom.temporal
    if spec.version != "v2" or crit.kind != "exclusion" or atom.negated:
        return False
    if atom.value is not None and atom.value.value is not None:
        return False
    if len(atom.concepts) > 1 and atom.concept_logic != "any":
        return False
    rel = TemporalRelation(t.relation) if t else None
    if rel not in _ALWAYS_BY_T0 or (t is not None and _norm(t.anchor) not in ctx.t0_names):
        return False
    tz = spec.time_zero
    return Domain(ref.domain) == Domain(tz.domain) and bool(set(ids) & set(tz.concept_ids))


def _atom(ctx: _Ctx, crit: Criterion, atom: CriterionAtom, warnings: list[str],
          k: int | None = None) -> tuple[str, str]:  # fmt: skip
    """SQL predicate and a readable description for one atom (``k``: A2, at least k of its
    concepts)."""
    t = atom.temporal
    rel = TemporalRelation(t.relation) if t else None
    # Design problems first: they hold whatever the concept mapping.
    problem = design_problem(crit, atom, anchor_is_t0=False)
    if problem is None and t is not None and ctx.anchor(t.anchor)[1]:
        problem = design_problem(crit, atom, anchor_is_t0=True)  # look-ahead past time zero
    if problem:
        raise _Skip(problem)

    parts, desc, dropped = [], [], 0
    for ref in atom.concepts:
        if ref.domain == Domain.DEMOGRAPHIC:
            sql, d = _demographic(atom, ref, warnings)
            parts.append(sql)
            desc.append(d)
            continue
        key = concept_key(crit, ref.name)
        ids = ctx.ids_for(key, ref)
        ratio = ctx.spec.ratios.get(key) if ctx.spec.version == "v2" and not ids else None
        if ratio is not None and Domain(ref.domain) == Domain.MEASUREMENT and atom.value \
                and atom.value.value is not None:  # fmt: skip
            sql, d = _record(ctx, Domain.MEASUREMENT, ratio.numerator, atom, rel, warnings,
                             ratio=ratio)  # fmt: skip
            parts.append(sql)
            desc.append(f"{ref.name}: {d}")
            continue
        if ids and _is_index_event(ctx, crit, atom, ref, ids):
            raise _Skip(f"'{ref.name}' is the time-zero event, which every patient has at time "
                        "zero: as an exclusion it would remove the whole cohort, so it is not "
                        "applied (compiler-v2; a qualifier the draft dropped cannot be seen)")
        if not ids:
            if ref.status == MappingStatus.UNMAPPABLE and atom.concept_logic == "any" \
                    and len(atom.concepts) > 1:  # fmt: skip
                warnings.append(f"'{ref.name}' is unmappable and left out of the 'any' list")
                dropped += 1
                continue
            unmappable = ref.status == MappingStatus.UNMAPPABLE
            raise _Skip(f"'{ref.name}': "
                        + ("unmappable" if unmappable else "no approved concept set"))
        sql, d = _record(ctx, Domain(ref.domain), ids, atom, rel, warnings)
        parts.append(sql)
        desc.append(f"{ref.name}: {d}")
    if not parts:
        raise _Skip("no concept left to compile")
    if k is not None and dropped:  # A2: a patient may meet the items that cannot be seen
        k_seen = max(1, k - dropped)
        warnings.append(f"compiler-v2 A2: {dropped} listed item(s) cannot be seen, so at least "
                        f"{k_seen} of the {len(parts)} found (not {k}): no patient is excluded "
                        "who might meet the criterion")  # fmt: skip
        k = k_seen
    if k is not None:
        sql = "((" + " + ".join(f"CAST(coalesce({p}, FALSE) AS INTEGER)" for p in parts) \
            + f") >= {k})"  # fmt: skip
        text = f"at least {k} of: " + "; ".join(desc)
        if atom.negated:
            return f"(NOT {sql})", f"NOT ({text})"
        return sql, text
    joiner = " AND " if atom.concept_logic == "all" else " OR "
    sql = "(" + joiner.join(f"coalesce({p}, FALSE)" for p in parts) + ")"
    text = f"{atom.concept_logic} of: " + "; ".join(desc) if len(desc) > 1 else desc[0]
    if atom.negated:
        return f"(NOT {sql})", f"NOT ({text})"
    return sql, text


def _ratio_den(table: str, col: str, x: str, ratio: RatioDef, descendants: bool) -> str:
    """The nearest denominator value within RATIO_WINDOW before the numerator record ``r``."""
    xd = x.replace("r.", "d.")
    val = ("(CASE WHEN d.value_as_number > 1 THEN d.value_as_number / 100.0 "
           "ELSE d.value_as_number END)") if ratio.denominator_percent else "d.value_as_number"
    return (f"(SELECT {val} FROM {table} d WHERE d.person_id = r.person_id AND "
            f"{_in_set(f'd.{col}', ratio.denominator, descendants)} AND {xd} <= {x} AND "
            f"{xd} >= {x} - {_interval(RATIO_WINDOW)} AND d.value_as_number IS NOT NULL "
            f"ORDER BY {xd} DESC LIMIT 1)")  # fmt: skip


def _record(ctx: _Ctx, dom: Domain, ids: list[int], atom: CriterionAtom,
            rel: TemporalRelation | None, warnings: list[str],
            ratio: RatioDef | None = None) -> tuple[str, str]:  # fmt: skip
    table, col, _, _ = EVENT_TABLE[dom]
    x = _time("r", dom)
    t = atom.temporal
    y, y_is_t0 = ctx.anchor(t.anchor) if t else ("b.t0", True)
    where = ["r.person_id = b.person_id",_in_set(f"r.{col}", ids, ctx.spec.descendants)]
    w = t.window if t else None
    after = rel in (TemporalRelation.X_AFTER_Y, TemporalRelation.X_WITHIN_T_AFTER_Y)
    if rel in (TemporalRelation.X_WITHIN_T_BEFORE_Y, TemporalRelation.X_WITHIN_T_AFTER_Y) \
            and w is None:  # fmt: skip
        warnings.append("'within' without a window: read as any time up to / after the anchor")
        # "Onset within [missing] before randomization" includes onset at randomization.
        rel = TemporalRelation.X_AT_Y if rel == TemporalRelation.X_WITHIN_T_BEFORE_Y \
            else TemporalRelation.X_AFTER_Y  # fmt: skip
    anchor_txt = "time zero" if y_is_t0 else f"'{t.anchor}'"
    latest = dom == Domain.MEASUREMENT and rel in (None, TemporalRelation.X_AT_Y)
    if rel == TemporalRelation.X_BEFORE_Y:
        where.append(f"{x} < {y}")
        d = f"before {anchor_txt}"
    elif rel == TemporalRelation.X_WITHIN_T_BEFORE_Y:
        where.append(f"{x} BETWEEN {y} - {_interval(w)} AND {y}")
        d = f"within {w.amount:g} {w.unit}(s) before {anchor_txt}"
    elif rel == TemporalRelation.X_AFTER_Y:
        where.append(f"{x} > {y}")
        d = f"after {anchor_txt}"
    elif rel == TemporalRelation.X_WITHIN_T_AFTER_Y:
        where.append(f"{x} BETWEEN {y} AND {y} + {_interval(w)}")
        d = f"within {w.amount:g} {w.unit}(s) after {anchor_txt}"
    elif latest:
        lb = ctx.spec.measurement_lookback
        where.append(f"{x} BETWEEN {y} - {_interval(lb)} AND {y}")
        d = f"latest value within {lb.amount:g} {lb.unit}(s) before {anchor_txt}"
    else:
        where.append(f"{x} <= {y}")
        d = f"any record up to {anchor_txt}"
    if after:
        warnings.append("records after time zero are not used (no look-ahead)")
    if not y_is_t0:
        where.append(f"{x} <= b.t0")  # no look-ahead, whatever the anchor
    concept_txt = f"{dom} {{{_ids(ids)}}}" + ("+descendants" if ctx.spec.descendants else "")
    v = atom.value
    factors = (unit_factors(v.unit, " ".join(c.name for c in atom.concepts))
               if v is not None and dom == Domain.MEASUREMENT and ratio is None
               else None)  # fmt: skip
    src, val = f"{table} r", "r.value_as_number"
    if ratio is not None:
        den = _ratio_den(table, col, x, ratio, ctx.spec.descendants)
        val = f"(r.value_as_number / nullif({den}, 0))"
        where.append(f"{den} IS NOT NULL")
        concept_txt = (f"ratio of Measurement {{{_ids(ratio.numerator)}}} to the nearest "
                       f"Measurement {{{_ids(ratio.denominator)}}} within "
                       f"{RATIO_WINDOW.amount:g} {RATIO_WINDOW.unit}s before it"
                       + (" (a denominator above 1 is a percentage: / 100)"
                          if ratio.denominator_percent else ""))  # fmt: skip
        warnings.append("compiler-v2 A1: ratio computed from its two measurements")
    elif factors:
        src = f"{table} r LEFT JOIN concept u ON u.concept_id = r.unit_concept_id"
        val = _converted("r.value_as_number", factors)
        warnings.append(f"values recorded in {', '.join(k for k, f in factors.items() if f != 1)}"
                        f" are converted to {v.unit}; other units are read as they are")
    elif v is not None and v.unit:
        warnings.append(f"units are not converted: values are read as {v.unit}")
    cond = " AND ".join(where)
    if ratio is not None and latest and v is not None:
        sql = (f"(SELECT {val} FROM {src} WHERE {cond} "
               f"AND r.value_as_number IS NOT NULL ORDER BY {x} DESC LIMIT 1)")
        return f"({_value_sql(sql, v)})", f"{concept_txt}, {d} {_bound(v)}"
    if latest and v is not None:
        sql = (f"(SELECT {val} FROM {src} WHERE {cond} "
               f"AND r.value_as_number IS NOT NULL ORDER BY {x} DESC LIMIT 1)")
        return f"({_value_sql(sql, v)})", f"{concept_txt}, {d} {_bound(v)}"
    if v is not None:
        cond += f" AND {_value_sql(val, v)}"
        d += f", value {_bound(v)}"
    return f"EXISTS (SELECT 1 FROM {src} WHERE {cond})", f"{concept_txt}, {d}"


def _criterion(ctx: _Ctx, crit: Criterion) -> CompiledCriterion:
    out = CompiledCriterion(id=crit.id, kind=crit.kind, text=crit.text, status="compiled")
    if not crit.emulable:
        out.status = "not_emulable"
        out.reasons.append("administrative criterion: not emulable, excluded with reason")
        return out
    if not crit.atoms:
        out.status = "not_compiled"
        out.reasons.append("no atoms")
        return out
    preds = []
    k_atoms = k_concepts = None
    kn = k_of_n(crit.text) if ctx.spec.version == "v2" else None
    if kn is not None:
        k, n = kn
        single = crit.atoms[0] if len(crit.atoms) == 1 else None
        listed = len(crit.atoms) if crit.atom_logic == "any" and len(crit.atoms) > 1 else \
            len(single.concepts) if single is not None and single.concept_logic == "any" \
            else 0  # fmt: skip
        if listed < k or (n is not None and listed != n):
            out.warnings.append(f"compiler-v2 A2: the text asks for {k} of "
                                f"{n if n is not None else 'a list'}, but the draft lists "
                                f"{listed} item(s): compiled as drafted")  # fmt: skip
        elif single is not None and len(crit.atoms) == 1:
            k_concepts = k
        else:
            k_atoms = k
        if k_atoms or k_concepts:
            out.warnings.append(f"compiler-v2 A2: at least {k} of {listed}")
    for i, atom in enumerate(crit.atoms, 1):
        try:
            sql, d = _atom(ctx, crit, atom, out.warnings, k=k_concepts)
        except _Skip as e:
            out.reasons.append(f"atom {i}: {e}" if len(crit.atoms) > 1 else str(e))
            continue
        preds.append(sql)
        out.description.append(d)
    if out.reasons:
        out.status, out.description = "not_compiled", []
        return out
    if k_atoms:
        out.predicate = "((" + " + ".join(f"CAST(coalesce({p}, FALSE) AS INTEGER)"
                                         for p in preds) + f") >= {k_atoms})"  # fmt: skip
        out.column = "c_" + _column(crit.id)
        return out
    joiner = " AND " if crit.atom_logic == "all" else " OR "
    out.predicate = "(" + joiner.join(preds) + ")"
    out.column = "c_" + _column(crit.id)
    return out


# --- the queries -------------------------------------------------------------------------------


def _base_ctes(protocol: TargetTrialProtocol, spec: CompileSpec) -> str:
    tz = spec.time_zero
    table, col, _, _ = EVENT_TABLE[Domain(tz.domain)]
    agg = "min" if tz.occurrence == "first" else "max"
    offset = protocol.time_zero.offset if protocol.time_zero else None
    shift = f" + {_interval(offset)}" if offset and offset.amount else ""
    birth = ("coalesce(p.birth_datetime, CAST(make_date(p.year_of_birth, "
             "coalesce(p.month_of_birth, 7), coalesce(p.day_of_birth, 1)) AS TIMESTAMP))")
    first = f"""SELECT e.person_id, {agg}({_time('e', Domain(tz.domain))}) AS t0
  FROM {table} e
  WHERE {_in_set(f'e.{col}', tz.concept_ids, spec.descendants)}
  GROUP BY e.person_id"""  # fmt: skip
    if spec.time_zero_after:
        lb, win = _interval(spec.measurement_lookback), _interval(spec.time_zero_window)
        events = []
        for ev in spec.time_zero_after:
            t_, c_, _, _ = EVENT_TABLE[Domain(ev.domain)]
            x = _time("r", Domain(ev.domain))
            src, val = f"{t_} r", ""
            if ev.value is not None and ev.value.value is not None:
                expr = "r.value_as_number"
                factors = (unit_factors(ev.value.unit, ev.note or "")
                           if ev.domain == Domain.MEASUREMENT else None)  # fmt: skip
                if factors:
                    src = f"{t_} r LEFT JOIN concept u ON u.concept_id = r.unit_concept_id"
                    expr = _converted(expr, factors)
                val = f" AND {_value_sql(expr, ev.value)}"
            events.append(f"(SELECT min({x}) FROM {src} WHERE r.person_id = i.person_id AND "
                          f"{_in_set(f'r.{c_}', ev.concept_ids, spec.descendants)} AND "
                          f"{x} >= i.t0 - {lb} AND {x} <= i.t0 + {win}{val})")  # fmt: skip
        first = f"""SELECT person_id, t0 FROM (
    SELECT i.person_id, {_all_of(['i.t0', *events])} AS t0
    FROM ({first}) i
  ) WHERE t0 IS NOT NULL"""  # fmt: skip
    return f"""idx AS (
  SELECT person_id, t0{shift} AS t0 FROM ({first})
),
base AS (
  -- index inside an observation period, and alive at time zero
  SELECT idx.person_id, idx.t0, p.gender_concept_id,
         date_diff('second', {birth}, idx.t0) / 86400.0 / 365.25 AS age,
         CAST(op.observation_period_end_date AS TIMESTAMP) + INTERVAL '1 day' AS obs_end
  FROM idx
  JOIN person p ON p.person_id = idx.person_id
  JOIN observation_period op ON op.person_id = idx.person_id
   AND CAST(idx.t0 AS DATE) BETWEEN op.observation_period_start_date
                                AND op.observation_period_end_date
  WHERE NOT EXISTS (SELECT 1 FROM death d WHERE d.person_id = idx.person_id
                    AND d.death_date < CAST(idx.t0 AS DATE))
)"""  # fmt: skip


def _flags_cte(criteria: list[CompiledCriterion]) -> str:
    cols = "".join(f",\n         {c.predicate} AS {c.column}" for c in criteria if c.column)
    inc = [c.column for c in criteria if c.column and c.kind == "inclusion"]
    exc = [c.column for c in criteria if c.column and c.kind == "exclusion"]
    elig = " AND ".join(inc + [f"NOT {c}" for c in exc]) or "TRUE"
    return f"""flags AS (
  SELECT b.person_id, b.t0, b.obs_end, b.age, b.gender_concept_id{cols}
  FROM base b
),
cohort AS (
  SELECT *, ({elig}) AS eligible FROM flags
)"""


def _days_of(d: Duration) -> float:
    return d.amount * _SECONDS[d.unit] / 86400


def _horizon(protocol: TargetTrialProtocol) -> Duration:
    primary = next((o for o in protocol.outcomes if o.primary), None)
    h = (primary.horizon if primary else None) or protocol.follow_up.horizon
    if h is None:
        raise CompileError("no follow-up horizon in the primary outcome or follow_up")
    return h


def _initiation(ctx: _Ctx, arm, lower: str, notes: list[str]) -> str | None:
    """SQL for when the arm's strategy starts: the time all its components have started at
    or after ``lower``; None (with a note) if a component has no approved concept set."""
    components = list({_norm(c.concept.name): c for c in arm.components}.values())
    if len(components) < len(arm.components):
        notes.append(f"'{arm.label}' lists the same component more than once; counted once")
    starts = []
    for comp in components:
        ids = ctx.ids_for(f"T:{arm.label}:{comp.concept.name}", comp.concept)
        if not ids:
            notes.append(f"frame not compiled: '{arm.label}' component '{comp.concept.name}' "
                         "has no approved concept set")
            return None
        dom = Domain(comp.concept.domain)
        table, col, _, _ = EVENT_TABLE[dom]
        x = _time("r", dom)
        starts.append(f"(SELECT min({x}) FROM {table} r WHERE r.person_id = c.person_id AND "
                      f"{_in_set(f'r.{col}', ids, ctx.spec.descendants)} AND {x} >= {lower})")
    if not starts:
        notes.append(f"frame not compiled: '{arm.label}' has no components")
        return None
    if len(starts) > 1:
        notes.append(f"initiation of '{arm.label}' is when all {len(starts)} components have "
                     "started")
    return _all_of(starts)


def _frame(ctx: _Ctx, notes: list[str]) -> tuple[str, list[str]] | None:
    p, spec = ctx.protocol, ctx.spec
    arms = [a for a in p.treatment_strategies if not a.is_comparator]
    comparators = [a for a in p.treatment_strategies if a.is_comparator]
    if len(arms) != 1 or len(comparators) != 1:
        notes.append("frame not compiled: needs exactly one treatment and one comparator arm")
        return None
    arm, comp = arms[0], comparators[0]
    comp_names = [c.concept.name for c in comp.components]
    active = bool(comp_names) and not all(_is_placebo(n) for n in comp_names)
    pre = arm.initiation_before
    lower = f"c.t0 - {_interval(pre)}" if pre else "c.t0"
    rx = _initiation(ctx, arm, lower, notes)
    if rx is None:
        return None
    cx = grace = None
    if not active:
        if comp_names:
            notes.append(f"comparator components {', '.join(comp_names)}: placebo or usual "
                         "care has no real-world record, so the comparator is no initiation")
        notes.append(f"treated: '{arm.label}' initiated after time zero and before follow-up "
                     f"ends; comparator '{comp.label}' is no initiation")
    else:
        grace = arm.grace_period or comp.grace_period
        if grace is None:
            notes.append("frame not compiled: an active comparator needs a grace period (the "
                         "window after time zero in which either strategy starts)")
            return None
        cx = _initiation(ctx, comp, lower, notes)
        if cx is None:
            return None
        notes.append(f"active comparator: '{arm.label}' vs '{comp.label}'. Eligible patients "
                     f"who start either within {grace.amount:g} {grace.unit}(s) of time zero "
                     "are assigned to the one they start first; patients who start neither, "
                     "or both at the same time, are left out. Follow-up starts at that "
                     "initiation (new-user, active-comparator design); confounders are read "
                     "at time zero.")
    if pre:
        notes.append(f"initiation up to {pre.amount:g} {pre.unit}(s) before time zero counts as "
                     "initiation at time zero (the strategy starts before the defining event)")
    t = "c.fu_start" if active else "c.t0"

    primaries = [o for o in p.outcomes if o.primary]
    if not primaries:
        notes.append("frame not compiled: the protocol has no primary outcome")
        return None
    try:
        h = _horizon(p)
    except CompileError as e:
        notes.append(f"frame not compiled: {e}")
        return None
    death = ("(SELECT min(coalesce(d.death_datetime, CAST(d.death_date AS TIMESTAMP) "
             "+ INTERVAL '12 hours')) FROM death d WHERE d.person_id = c.person_id)")
    primary = primaries[0]
    if len(primaries) > 1:
        notes.append(f"{len(primaries)} primary outcomes: the first, '{primary.name}', is "
                     "analysed; " + "; ".join(f"'{o.name}'" for o in primaries[1:])
                     + " not analysed")  # fmt: skip
    ids = ctx.ids_for(f"O:{primary.name}", primary.concept) if primary.concept else None
    if spec.outcome is not None:
        parts = []
        for ev in spec.outcome.events:
            dom = Domain(ev.domain)
            table, col, _, _ = EVENT_TABLE[dom]
            x = _time("r", dom)
            parts.append(f"(SELECT min({x}) FROM {table} r WHERE r.person_id = c.person_id AND "
                         f"{_in_set(f'r.{col}', ev.concept_ids, spec.descendants)} "
                         f"AND {x} > {t})")  # fmt: skip
        if spec.outcome.sofa_organ is not None:
            if spec.severity is None:
                raise CompileError("an organ-failure outcome needs the severity set (v2)")
            parts.append(organ_failure_sql(spec.severity, spec.outcome.sofa_organ, t0=t,
                                           descendants=spec.descendants))
        if spec.outcome.death:
            parts.append(death)
        if not parts:
            raise CompileError("the outcome spec has no events and excludes death")
        outcome = parts[0] if len(parts) == 1 else f"least({', '.join(parts)})"
        what = [f"{ev.domain} {{{_ids(ev.concept_ids)}}}" for ev in spec.outcome.events]
        what += ([f"any SOFA organ score >= {spec.outcome.sofa_organ}"]
                 if spec.outcome.sofa_organ is not None else [])
        what += ["death"] if spec.outcome.death else []
        notes.append(f"outcome '{primary.name}' (reviewed definition): first of "
                     f"{', '.join(what)} after time zero"
                     + (f" ({spec.outcome.note})" if spec.outcome.note else "")
                     + ("" if spec.outcome.death else "; death censors"))  # fmt: skip
    elif ids:
        dom = Domain(primary.concept.domain)
        table, col, _, _ = EVENT_TABLE[dom]
        x = _time("r", dom)
        outcome = (f"(SELECT min({x}) FROM {table} r WHERE r.person_id = c.person_id AND "
                   f"{_in_set(f'r.{col}', ids, spec.descendants)} AND {x} > {t})")
        notes.append(f"outcome '{primary.name}': first {dom} record after time zero; death "
                     "censors")
    elif _death_only(primary.name, v2=spec.version == "v2"):
        outcome = None
        notes.append(f"outcome '{primary.name}': all-cause death (death table)")
    else:
        why = "a composite or non-death outcome" if any(
            w in _norm(primary.name).split() for w in _DEATH_WORDS) else "no approved concept set"
        notes.append(f"frame not compiled: outcome '{primary.name}' is {why}; define it in the "
                     "compile spec ('outcome': events and whether death counts)")
        return None
    end_event = primary.end_event or p.follow_up.end_event
    if end_event:
        notes.append(f"end event '{end_event}' is not compiled yet: follow-up runs to the "
                     "horizon or the end of observation")
    notes.append(f"follow-up: {h.amount:g} {h.unit}(s) from "
                 f"{'initiation' if active else 'time zero'}, ended early by the end of the "
                 "observation period")

    conf_cols, conf_sql = [], []
    conf_sets: dict[str, tuple[str, set[int]]] = {}  # column -> (domain, concept IDs)
    for ref in p.assignment.confounders:
        name = _column(ref.name)
        if ref.domain == Domain.DEMOGRAPHIC:
            n = _norm(ref.name)
            col = "age" if n == "age" else "female" if n in ("sex", "gender", "female") else None
            if col is not None and col in conf_cols:  # SCORING item 41, F1
                notes.append(f"confounder '{ref.name}' left out: listed twice (one column, "
                             "not two)")
                continue
            if n == "age":
                conf_sql.append("c.age")
                conf_cols.append("age")
            elif n in ("sex", "gender", "female"):
                conf_sql.append(f"CAST(c.gender_concept_id = {FEMALE} AS INTEGER) AS female")
                conf_cols.append("female")
            else:
                notes.append(f"confounder '{ref.name}' left out: no person-table field")
            continue
        if name in conf_cols:  # SCORING item 41, F1: one column per name
            notes.append(f"confounder '{ref.name}' left out: listed twice (one column, not two)")
            continue
        cids = ctx.ids_for(f"C:{ref.name}", ref)
        if not cids:
            notes.append(f"confounder '{ref.name}' left out: no approved concept set")
            continue
        dom = Domain(ref.domain)
        conf_sets[name] = (dom.value, set(cids))
        table, col, _, _ = EVENT_TABLE[dom]
        x = _time("r", dom)
        cond = (f"r.person_id = c.person_id AND {_in_set(f'r.{col}', cids, spec.descendants)} "
                f"AND {x} <= c.t0")  # fmt: skip
        if dom == Domain.MEASUREMENT:
            lb = spec.measurement_lookback
            conf_sql.append(f"(SELECT r.value_as_number FROM {table} r WHERE {cond} AND {x} >= "
                            f"c.t0 - {_interval(lb)} AND r.value_as_number IS NOT NULL "
                            f"ORDER BY {x} DESC LIMIT 1) AS {name}")  # fmt: skip
            notes.append(f"confounder {name}: latest value within {lb.amount:g} {lb.unit}(s) "
                         "before time zero (missing stays missing)")
        else:
            conf_sql.append(f"CAST(EXISTS (SELECT 1 FROM {table} r WHERE {cond}) AS INTEGER) "
                            f"AS {name}")
            notes.append(f"confounder {name}: any record up to time zero")
        conf_cols.append(name)

    if spec.version == "v2" and spec.severity is not None:
        added = []
        for name, expr in _severity_baseline(spec.severity, spec.descendants).items():
            if name in conf_cols:
                continue
            same = _same_confounder(name, spec.severity.items.get(name), conf_sets)
            if same is not None:
                notes.append(f"B2 severity covariate {name} left out: the protocol's confounder "
                             f"{same} is the same measurement (one column, not two)")
                ctx.sev_alias[name] = same
                continue
            conf_sql.append(f"{expr} AS {name}")
            conf_cols.append(name)
            added.append(name)
        notes.append(f"B2 standard severity covariates ({spec.severity.rules}): "
                     f"{', '.join(added)}; drugs and procedures in the {LOOKBACK_HOURS} h before "
                     "time zero, measurements the latest value in that window (missing stays "
                     "missing)")  # fmt: skip
    ev = "c.death_time" if outcome is None else "c.outcome_time"
    label = "death" if outcome is None else "outcome"
    ends = "c.death_time, c.admin_end" if outcome is None else \
        "c.death_time, c.outcome_time, c.admin_end"  # fmt: skip
    select_conf = "".join(f",\n       {s}" for s in conf_sql)
    if active:
        ok = "{0} IS NOT NULL AND {0} <= c.t0 + " + _interval(grace)
        rx_ok, cx_ok = ok.format("c.rx_start"), ok.format("c.cx_start")
        first = f"""fu0 AS (
  SELECT c.*, {rx} AS rx_start, {cx} AS cx_start
  FROM cohort c WHERE c.eligible
),
ac AS (
  SELECT c.*, CASE WHEN {rx_ok} AND NOT coalesce({cx_ok} AND c.cx_start <= c.rx_start, FALSE)
                   THEN 1
                   WHEN {cx_ok} AND NOT coalesce({rx_ok} AND c.rx_start <= c.cx_start, FALSE)
                   THEN 0 END AS arm
  FROM fu0 c
),
fu AS (
  SELECT c.*, greatest(c.t0, CASE WHEN c.arm = 1 THEN c.rx_start ELSE c.cx_start END)
              AS fu_start
  FROM ac c WHERE c.arm IS NOT NULL
),
fu2 AS (
  SELECT c.*, {death} AS death_time{f', {outcome} AS outcome_time' if outcome else ''},
         least({t} + {_interval(h)}, c.obs_end) AS admin_end
  FROM fu c
),"""  # fmt: skip
        treated, treat_start = "c.arm", "0.0"
    else:
        first = f"""fu2 AS (
  SELECT c.*, {death} AS death_time{f', {outcome} AS outcome_time' if outcome else ''},
         least(c.t0 + {_interval(h)}, c.obs_end) AS admin_end,
         {rx} AS rx_start
  FROM cohort c WHERE c.eligible
),"""  # fmt: skip
        treated = "CAST(coalesce(c.rx_start < c.end_time, FALSE) AS INTEGER)"
        treat_start = (f"CASE WHEN c.rx_start < c.end_time "
                       f"THEN greatest({_days('c.t0', 'c.rx_start')}, 0) END")  # fmt: skip
    sql = f""",
{first}
o AS (
  SELECT c.*, least({ends}) AS end_time,
         coalesce({ev} = least({ends}), FALSE) AS hit
  FROM fu2 c
)
SELECT c.person_id{select_conf},
       {treated} AS treated,
       {treat_start} AS treat_start,
       {_days(t, 'c.end_time')} AS time,
       CAST(c.hit AS INTEGER) AS event,
       CASE WHEN c.hit THEN '{label}'
            WHEN coalesce(c.death_time = c.end_time, FALSE) THEN 'death'
            WHEN c.end_time = {t} + {_interval(h)} THEN 'end_of_follow_up'
            ELSE 'end_of_observation' END AS end_reason
FROM o c
ORDER BY c.person_id"""  # fmt: skip
    cols = ["person_id", *conf_cols, "treated", "treat_start", "time", "event", "end_reason"]
    return sql, cols


def _same_confounder(name: str, item, conf_sets: dict[str, tuple[str, set[int]]]) -> str | None:
    """compiler-v2 (item 39): the protocol confounder that duplicates a severity item, if any:
    same domain, and a shared concept ID or every word of the item's name in the confounder's
    ("serum_lactate" for "lactate")."""
    if item is None:
        return None
    words = set(name.split("_"))
    for col, (dom, ids) in conf_sets.items():
        if dom != item.domain:
            continue
        if ids & set(item.concept_ids) or words <= set(col.split("_")):
            return col
    return None


def _severity_baseline(sev: SeveritySet, descendants: bool) -> dict[str, str]:
    """B2: SQL for each standard severity column at time zero (alias ``c``)."""
    lb = _interval(LOOKBACK_HOURS * 3600)
    out = {"age": "c.age",
           "female": f"CAST(c.gender_concept_id = {FEMALE} AS INTEGER)"}  # fmt: skip
    planned = " OR ".join(f"lower(v.visit_source_value) LIKE '%{w}%'" for w in ELECTIVE)
    out["emergency_admission"] = (
        "(SELECT CASE WHEN v.visit_source_value IS NULL THEN NULL "
        f"WHEN {planned} THEN 0 ELSE 1 END FROM visit_occurrence v "
        "WHERE v.person_id = c.person_id AND v.visit_concept_id IN (9201, 262) "
        "AND v.visit_start_datetime <= c.t0 "
        "ORDER BY v.visit_start_datetime DESC LIMIT 1)")  # fmt: skip
    for name, item in sev.items.items():
        if name.startswith("sofa_"):
            continue  # SOFA's parts: scored together below
        dom = Domain(item.domain)
        table, col, _, _ = EVENT_TABLE[dom]
        x = _time("r", dom)
        ids = _in_set(f"r.{col}", item.concept_ids, item.descendants or descendants)
        if dom == Domain.MEASUREMENT:
            out[name] = (f"(SELECT r.value_as_number FROM {table} r WHERE r.person_id = "
                         f"c.person_id AND {ids} AND {x} <= c.t0 AND {x} >= c.t0 - {lb} AND "
                         f"r.value_as_number IS NOT NULL ORDER BY {x} DESC LIMIT 1)")  # fmt: skip
        elif dom == Domain.DRUG:
            end = "coalesce(r.drug_exposure_end_datetime, " + x + ")"
            out[name] = (f"CAST(EXISTS (SELECT 1 FROM {table} r WHERE r.person_id = c.person_id "
                         f"AND {ids} AND {x} <= c.t0 AND {end} >= c.t0 - {lb}) AS INTEGER)")
        else:
            out[name] = (f"CAST(EXISTS (SELECT 1 FROM {table} r WHERE r.person_id = c.person_id "
                         f"AND {ids} AND {x} <= c.t0 AND {x} >= c.t0 - {lb}) AS INTEGER)")
    if any(n.startswith("sofa_") for n in sev.items):
        out["sofa"] = sofa_sql(sev, descendants=descendants)["sofa"]
    return out


def _severity_tv(sev: SeveritySet, descendants: bool, grace: Duration,
                 alias: dict[str, str] | None = None) -> tuple[str, list[str]]:  # fmt: skip
    """B2/B1: the time-varying severity records after time zero and within the grace period,
    one row per record: person_id, time (days from time zero), and the item's column. An item
    merged into a protocol confounder (``alias``) takes that confounder's column, so its
    baseline is the confounder's value."""
    alias = alias or {}
    items = [n for n in TIME_VARYING if n in sev.items]
    cols = list(dict.fromkeys(alias.get(n, n) for n in items))
    parts = []
    for item_name in items:
        name = alias.get(item_name, item_name)
        item = sev.items[item_name]
        dom = Domain(item.domain)
        table, col, _, _ = EVENT_TABLE[dom]
        x = _time("r", dom)
        ids = _in_set(f"r.{col}", item.concept_ids, item.descendants or descendants)
        val = "r.value_as_number" if dom == Domain.MEASUREMENT else "1.0"
        sel = ", ".join(f"{val} AS {n}" if n == name else f"CAST(NULL AS DOUBLE) AS {n}"
                        for n in cols)  # fmt: skip
        parts.append(f"SELECT e.person_id, {_days('e.t0', x)} AS time, {sel} FROM {table} r "
                     f"JOIN el e ON r.person_id = e.person_id WHERE {ids} AND {x} > e.t0 AND "
                     f"{x} <= e.t0 + {_interval(grace)}"
                     + (" AND r.value_as_number IS NOT NULL" if dom == Domain.MEASUREMENT
                        else ""))  # fmt: skip
    sql = ("el AS (SELECT person_id, t0 FROM cohort WHERE eligible)\n"
           + "\nUNION ALL\n".join(parts) + "\nORDER BY person_id, time")
    return sql, ["person_id", "time", *cols]


def compile_protocol(protocol: TargetTrialProtocol, spec: CompileSpec) -> CompiledCohort:
    """Compile the protocol's eligibility (and, where it can, the analysis frame) to SQL."""
    ctx = _Ctx(protocol, spec)
    criteria = [_criterion(ctx, c) for c in protocol.eligibility]
    bad = [c for c in criteria if c.status == "not_compiled"]
    if spec.strict and bad:
        raise CompileError("not compiled: " + "; ".join(f"{c.id}: {', '.join(c.reasons)}"
                                                        for c in bad))
    seen: dict[str, int] = {}
    for c in criteria:  # unique column names
        if c.column:
            seen[c.column] = seen.get(c.column, 0) + 1
            if seen[c.column] > 1:
                c.column += f"_{seen[c.column]}"
    ctes = _base_ctes(protocol, spec) + ",\n" + _flags_cte(criteria)
    cohort_sql = (f"WITH {ctes}\nSELECT * FROM cohort ORDER BY person_id")
    notes: list[str] = []
    frame = _frame(ctx, notes)
    lb = spec.measurement_lookback
    assumptions = [
        f"time zero: {spec.time_zero.occurrence} {spec.time_zero.domain} record of "
        f"{{{_ids(spec.time_zero.concept_ids)}}}"
        + (f" ({spec.time_zero.note})" if spec.time_zero.note else "")
        + "; it must fall inside an observation period, with the person alive",
        "time zero, randomization, enrollment and baseline all mean the index time",
        "eligibility reads only records at or before time zero (no look-ahead)",
        "'at the time of' an anchor means recorded at or before it; no temporal constraint "
        "means any record up to time zero",
        f"measurements: the latest value within {lb.amount:g} {lb.unit}(s) before the anchor, "
        "unless the criterion gives a window; a missing value means not met; units are not "
        "converted",
        "records with a date and no time are placed at midnight",
        "concept sets include descendants (concept_ancestor)" if spec.descendants
        else "concept sets are used as given (no descendants)",
        "criteria that are not compiled are left out of 'eligible' and listed above",
    ]  # fmt: skip
    for ev in spec.time_zero_after:
        w = spec.time_zero_window
        v = (f" with value {ev.value.comparator} {ev.value.value:g}"
             + (f" {ev.value.unit}" if ev.value.unit else "")) if ev.value and \
            ev.value.value is not None else ""  # fmt: skip
        assumptions.insert(1, f"time zero waits for the first {ev.domain} record of "
                              f"{{{_ids(ev.concept_ids)}}}{v} from {lb.amount:g} {lb.unit}(s) "
                              f"before to {w.amount:g} {w.unit}(s) after the time-zero event"
                              + (f" ({ev.note})" if ev.note else "")
                              + "; without one, a person has no time zero")  # fmt: skip
    for name, ev in spec.anchors.items():
        assumptions.append(f"anchor '{name}': {ev.occurrence} {ev.domain} record of "
                           f"{{{_ids(ev.concept_ids)}}} up to time zero")
    tv_sql, tv_cols = None, []
    arm = next((a for a in protocol.treatment_strategies if not a.is_comparator), None)
    if frame and spec.version == "v2" and spec.severity is not None and arm is not None \
            and arm.grace_period is not None and not any(
                n.startswith("active comparator:") for n in notes):  # fmt: skip
        body, tv_cols = _severity_tv(spec.severity, spec.descendants, arm.grace_period,
                                     ctx.sev_alias)  # fmt: skip
        tv_sql = f"WITH {ctes},\n{body}"
        notes.append(f"B1: severity ({', '.join(tv_cols[2:])}) recorded after time zero within "
                     f"the {arm.grace_period.amount:g}-{arm.grace_period.unit} grace period, for "
                     "the censoring weights only (never eligibility)")  # fmt: skip
    return CompiledCohort(
        protocol_id=protocol.protocol_id, protocol_version=protocol.version,
        protocol_hash=protocol.content_hash(), spec=spec, criteria=criteria,
        ctes=ctes, cohort_sql=cohort_sql, assumptions=assumptions, frame_notes=notes,
        horizon_days=_days_of(_horizon(protocol)) if frame else None,
        frame_sql=f"WITH {ctes}{frame[0]}" if frame else None,
        frame_columns=frame[1] if frame else [], tv_sql=tv_sql, tv_columns=tv_cols,
        design=(None if not frame else "active_comparator"
                if any(n.startswith("active comparator:") for n in notes)
                else "no_initiation"))  # fmt: skip


def spec_template(protocol: TargetTrialProtocol) -> dict:
    """A compile spec to fill in: time zero and every named anchor the criteria use."""
    tz = protocol.time_zero.anchor_event if protocol.time_zero else "time zero"
    t0_names = T0_ALIASES | {_norm(tz)}
    anchors = sorted({a.temporal.anchor for c in protocol.eligibility for a in c.atoms
                      if a.temporal and _norm(a.temporal.anchor) not in t0_names
                      and _norm(a.temporal.anchor).replace(" ", "_") != "time_zero"})  # fmt: skip
    blank = {"domain": "Visit", "concept_ids": [], "occurrence": "first", "note": ""}
    return {"time_zero": {**blank, "note": f"time zero: {tz}"},
            "anchors": {a: {**blank, "occurrence": "last", "note": ""} for a in anchors},
            "measurement_lookback": {"amount": 24, "unit": "hour"}, "strict": False}
