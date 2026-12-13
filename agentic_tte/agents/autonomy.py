"""Rules for the autonomous arm (SCORING.md Phase 3 item 34): the choices a reviewer makes at
concept review, made instead by fixed rules, recorded and labelled.

- ``choose_in_data`` (rules ``data-v2``; data-v1 never ran a trial): a proposed concept with
  no records in the data is replaced by the vocabulary candidate with the most records among
  those whose name matches the protocol's term (``name_match``); with none, by the standard
  concepts of the domain that are in use in the data and whose name matches the term (a
  measurement takes the one with the most records, other domains all of the best-matching
  ones); with none, the set is unmappable (its criterion is reported as not compiled). A
  visit named as intensive care is the ICU admission concept. A drug, procedure, device or
  measurement in an inclusion criterion that fewer than ``SPARSE`` of the persons with the
  time-zero admission have is unmappable too: the data barely record it, so waiting for it
  would leave no one. A treatment given intravenously keeps only the injectable forms of the
  drug that have records. Counts are whole-database aggregates, never split by arm or
  outcome; concept IDs come only from the vocabulary.
- ``time_zero_spec`` (rules ``tz-v1``): time zero is the first ICU admission (the first
  inpatient visit for a trial that never mentions intensive care), then waits for the
  time-stamped inclusion events: each positive drug, procedure or device atom, and each
  measurement atom with a numeric threshold, of an inclusion criterion whose atoms must all
  hold; for a criterion met by any of its atoms, the first of its drug, procedure or device
  atoms (its measurement alternatives are then conditions at time zero). Named anchors map to
  one of these events, or to hospital or ICU admission, or are left out.

``rules="data-v3"`` (SCORING item 39; data-v2 unchanged) adds, after data-v2's choices:
- **A1 ratio parts:** a measurement named as a ratio of two ("PaO2 / FiO2") that data-v2 left
  without concepts is searched as its two parts, each chosen by data-v2's rule, and kept as
  the sets ``<key>#numerator`` and ``<key>#denominator`` (compiler-v2 divides them).
- **A3 composite outcomes:** a primary outcome made of several events ("death or
  rehospitalization") is split into its components; death uses the death table, and every other
  component is searched as a condition, procedure or observation (data-v2's rule) and kept as
  ``O:<outcome>#<i>:<component>``. ``time_zero_spec(version="v2")`` defines the outcome only if
  every component has concepts; otherwise the trial fails as before.
- **A4 units:** a measurement chosen for a threshold whose most common recorded unit has a
  different dimension from the criterion's (or a unitless quantity such as pH against a
  concentration) is rejected and left unmapped, unless the compiler converts that unit exactly.

No LLM. The rules read the protocol, the vocabulary and record counts.
"""

from __future__ import annotations

import re

from pydantic import BaseModel

from agentic_tte.omop.compiler import (
    EVENT_TABLE,
    T0_ALIASES,
    _death_only,
    _in_set,
    spec_template,
    split_ratio,
    unit_factors,
)
from agentic_tte.omop.compiler import _norm as cnorm
from agentic_tte.omop.concept_sets import ConceptSet, ConceptSetBook
from agentic_tte.omop.gate import concept_key, suppress
from agentic_tte.protocol.models import Domain, TargetTrialProtocol

DATA_RULES = "data-v2"
DATA_RULES_V3 = "data-v3"
SPARSE = 0.01  # an inclusion event fewer than 1% of the base admissions have: not recorded
TZ_RULES = "tz-v1"
# Standard OMOP visit concepts, checked by name against the vocabulary (``check_visits``).
ICU_VISIT, INPATIENT_VISIT = 32037, 9201
VISIT_NAMES = {ICU_VISIT: "intensive care", INPATIENT_VISIT: "inpatient visit"}
_ICU_WORDS = re.compile(r"\b(icu|intensive care|critical care|critically ill)\b", re.I)
_IV = re.compile(r"\b(iv|i\.v\.|intravenous(ly)?|infusion|bolus|injection)\b", re.I)
_INJECTABLE = ("%inject%", "%intravenous%", "%infusion%")
_LOOK_AHEAD = {"x_after_y", "x_within_t_after_y"}
_EVENT_DOMAINS = {Domain.DRUG, Domain.PROCEDURE, Domain.DEVICE, Domain.MEASUREMENT}


class AutonomyNotes(BaseModel):
    rules: str
    notes: list[str]

    def to_markdown(self, title: str) -> str:
        return "\n".join([f"## {title} ({self.rules})", "", "Fixed rules, no person.", ""]
                         + [f"- {n}" for n in self.notes or ["nothing to change"]]) + "\n"


def check_visits(con) -> None:
    """The hand-chosen visit concepts must name what the rules mean (CLAUDE.md)."""
    for cid, want in VISIT_NAMES.items():
        row = con.execute("SELECT concept_name FROM concept WHERE concept_id = ?", [cid]).fetchone()
        if row is None or want not in row[0].lower():
            raise ValueError(f"concept {cid} is {row[0] if row else 'missing'!r}, not {want!r}")


# --- concept choice from record counts ----------------------------------------------------------


def _records(con, wanted: dict[str, list[int]], domain: Domain) -> dict[int, int]:
    """Records per candidate concept (with its descendants) in the domain's table."""
    ids = sorted({i for v in wanted.values() for i in v})
    if not ids or domain not in EVENT_TABLE:
        return {}
    table, col, _, _ = EVENT_TABLE[domain]
    values = ", ".join(f"({i})" for i in ids)
    sql = f"""
WITH cand(cid) AS (VALUES {values}),
x AS (SELECT cid, cid AS did FROM cand
      UNION SELECT a.ancestor_concept_id, a.descendant_concept_id FROM concept_ancestor a
      JOIN cand ON a.ancestor_concept_id = cand.cid)
SELECT x.cid, count(*) FROM {table} r JOIN x ON r.{col} = x.did GROUP BY x.cid"""
    return {int(c): int(n) for c, n in con.execute(sql).fetchall()}


_STOP = {"of", "the", "a", "an", "in", "on", "to", "for", "with", "by", "and", "or", "at",
         "per", "as", "level", "levels", "value", "values", "test", "serum", "plasma", "blood"}


def _content(text: str) -> list[str]:
    return [w for w in re.findall(r"[a-z0-9]+", text.lower()) if w not in _STOP and len(w) > 1]


def name_match(term: str, name: str) -> float:
    """How well a concept name matches a protocol term: the share of the term's content words
    (plural s dropped) found in the name; 0 unless the term's last word (its head) is found
    and, for a term of up to two words, every word is. "platelet count" matches "Platelets
    [#/volume] in Blood by Automated count" (1.0); "mean arterial pressure" matches "Mean blood
    pressure" (0.67); "underlying disease" does not match "Chronic kidney disease" (0)."""
    words, name_words = _content(term), _content(name)
    if not words:
        return 0.0

    def hit(w: str) -> bool:
        stem = w[:-1] if w.endswith("s") and len(w) > 3 else w
        return any(stem in x for x in name_words)

    hits = [hit(w) for w in words]
    share = sum(hits) / len(words)
    if not hits[-1] or (len(words) <= 2 and share < 1) or share < 2 / 3:
        return 0.0
    return share


def _in_use(con, domain: Domain, cache: dict) -> list[tuple[int, str, int]]:
    """Standard concepts of the domain with records in its table: (id, name, records)."""
    if domain not in cache:
        table, col, _, _ = EVENT_TABLE[domain]
        cache[domain] = [(int(i), n, int(k)) for i, n, k in con.execute(f"""
SELECT c.concept_id, c.concept_name, r.n FROM (SELECT {col} AS cid, count(*) AS n FROM {table}
  GROUP BY 1) r JOIN concept c ON c.concept_id = r.cid
WHERE c.standard_concept = 'S' AND c.domain_id = ?""", [domain.value]).fetchall()]
    return cache[domain]


def _persons(con, ids: list[int], domain: Domain, descendants: bool) -> int:
    table, col, _, _ = EVENT_TABLE[domain]
    return int(con.execute(f"SELECT count(DISTINCT person_id) FROM {table} r WHERE "
                           f"{_in_set(f'r.{col}', ids, descendants)}").fetchone()[0])


def _injectable(con, ids: list[int]) -> list[int]:
    """Drug concepts under ``ids`` whose name is an injectable form and that have records."""
    like = " OR ".join(f"lower(c.concept_name) LIKE '{p}'" for p in _INJECTABLE)
    sql = f"""
SELECT c.concept_id FROM concept c
WHERE ({_in_set('c.concept_id', ids, True)}) AND ({like})
  AND EXISTS (SELECT 1 FROM drug_exposure d WHERE d.drug_concept_id = c.concept_id)
ORDER BY c.concept_id"""
    return [int(r[0]) for r in con.execute(sql).fetchall()]


def _route(protocol: TargetTrialProtocol, key: str) -> str | None:
    for arm in protocol.treatment_strategies:
        for comp in arm.components:
            if key == f"T:{arm.label}:{comp.concept.name}":
                return " ".join(x for x in (comp.route, comp.dose) if x) or None
    return None


def _from_data(con, s, cache: dict) -> tuple[list[int], str] | None:
    """In-use standard concepts whose name matches the set's term (``name_match``)."""
    dom = Domain(s.domain)
    scored = [(name_match(s.concept_name, n), n, i, k) for i, n, k in _in_use(con, dom, cache)]
    scored = [x for x in scored if x[0] > 0]
    if not scored:
        return None
    top = max(x[0] for x in scored)
    best = sorted((x for x in scored if x[0] == top), key=lambda x: -x[3])
    if dom == Domain.MEASUREMENT:
        best = best[:1]
    names = "; ".join(f"{i} {n} ({suppress(k)})" for _, n, i, k in best[:5])
    more = f" and {len(best) - 5} more" if len(best) > 5 else ""
    return [x[2] for x in best], (f"data rule: no vocabulary candidate matching "
                                  f"'{s.concept_name}' has records; in use and matching the "
                                  f"name: {names}{more}")  # fmt: skip


def choose_in_data(con, book: ConceptSetBook, protocol: TargetTrialProtocol,
                   rules: str = DATA_RULES) -> tuple[ConceptSetBook, AutonomyNotes]:  # fmt: skip
    """The book with every open proposal moved to concepts that have records (rules data-v2;
    ``rules="data-v3"`` adds A1, A3 and A4, SCORING item 39)."""
    if rules not in (DATA_RULES, DATA_RULES_V3):
        raise ValueError(f"unknown data rules {rules!r}")
    out, notes = _choose_v2(con, book, protocol)
    if rules == DATA_RULES:
        return out, notes
    extra = _unit_check(con, out, protocol) + _ratio_parts(con, out, protocol) \
        + _composite_parts(con, out, protocol)  # fmt: skip
    return out, AutonomyNotes(rules=DATA_RULES_V3, notes=notes.notes + extra)


def _choose_v2(con, book: ConceptSetBook, protocol: TargetTrialProtocol
               ) -> tuple[ConceptSetBook, AutonomyNotes]:  # fmt: skip
    out = book.model_copy(deep=True)
    notes: list[str] = []
    icu = bool(_ICU_WORDS.search(protocol.model_dump_json()))
    open_sets = [s for s in out.sets if s.status in ("proposed", "no_match")
                 and Domain(s.domain) in EVENT_TABLE]  # fmt: skip
    counts: dict[int, int] = {}
    for dom in {Domain(s.domain) for s in open_sets}:
        counts |= _records(con, {s.key: [c.concept_id for c in s.candidates]
                                 for s in open_sets if Domain(s.domain) == dom}, dom)  # fmt: skip
    inclusion = {c.id for c in protocol.eligibility if c.kind == "inclusion"}
    base_visit = ICU_VISIT if icu else INPATIENT_VISIT
    base = None
    cache: dict = {}
    for s in open_sets:
        dom = Domain(s.domain)
        if dom == Domain.VISIT and icu and _ICU_WORDS.search(s.concept_name):
            s.concept_ids, s.status = [ICU_VISIT], "proposed"
            s.note = f"data rule: an ICU admission, Visit {ICU_VISIT} (the time-zero admission)"
            notes.append(f"`{s.key}`: {s.note}")
            continue
        top = s.candidates[0] if s.candidates else None
        have = [c for c in s.candidates if counts.get(c.concept_id, 0) > 0
                and name_match(s.concept_name, c.concept_name) > 0]  # fmt: skip
        if top is not None and counts.get(top.concept_id, 0) > 0:
            s.concept_ids, s.status = [top.concept_id], "proposed"
        elif have:
            best = max(have, key=lambda c: (counts[c.concept_id], -s.candidates.index(c)))
            s.concept_ids, s.status = [best.concept_id], "proposed"
            s.note = (f"data rule: {top.concept_id} {top.concept_name} has no records; "
                      f"{best.concept_id} {best.concept_name} has "
                      f"{suppress(counts[best.concept_id])}")  # fmt: skip
            notes.append(f"`{s.key}`: {s.note}")
        elif (found := _from_data(con, s, cache)) is not None:
            s.concept_ids, s.status = found[0], "proposed"
            s.note = found[1]
            notes.append(f"`{s.key}`: {s.note}")
        else:
            s.concept_ids, s.status = [], "no_match"
            s.note = ("data rule: no vocabulary candidate, and no concept in use in the data, "
                      "matches the name")  # fmt: skip
            notes.append(f"`{s.key}`: {s.note}; criteria that use it are not compiled")
            continue
        if (s.scope == "eligibility" and s.key.split(":", 1)[0] in inclusion
                and dom in _EVENT_DOMAINS):  # fmt: skip
            if base is None:
                base = _persons(con, [base_visit], Domain.VISIT, False)
            n = _persons(con, s.concept_ids, dom, s.include_descendants)
            if base and n < SPARSE * base:
                s.concept_ids, s.status = [], "no_match"
                s.note = (f"data rule: {suppress(n)} persons have a record, under "
                          f"{SPARSE:.0%} of the {suppress(base)} with the time-zero admission: "
                          "the data barely record it")  # fmt: skip
                notes.append(f"`{s.key}`: {s.note}; criteria that use it are not compiled")
                continue
        route = _route(protocol, s.key) if s.scope == "treatment" else None
        if route and _IV.search(route) and Domain(s.domain) == Domain.DRUG:
            inj = _injectable(con, s.concept_ids)
            if inj:
                s.concept_ids, s.include_descendants = inj, True
                msg = f"route '{route}': only the injectable forms with records ({len(inj)})"
            else:
                msg = f"route '{route}': no injectable form has records; route not restricted"
            s.note = "; ".join(x for x in (s.note, f"data rule: {msg}") if x)
            notes.append(f"`{s.key}`: {msg}")
    return out, AutonomyNotes(rules=DATA_RULES, notes=notes)


# --- data-v3 (SCORING item 39) ---------------------------------------------------------------

# A4: unit dimensions. A unit not listed has no known dimension and is never rejected.
_DIMENSIONS = [
    ("count per volume", re.compile(r"(per|/) ?(mm3|mm\^3|mm³|cubic millimet|(µ|u|micro)l\b|"
                                    r"microlit)|^k/ul$|10\*3|10\^3|thousand per|billion per",
                                    re.I)),
    ("amount per volume", re.compile(r"mol(e|es)? ?(/|per)|meq|equivalent|osm", re.I)),
    ("mass per volume", re.compile(r"^(k|m|µ|u|n|p)?g ?/ ?(d|c|m)?l$|gram per (deci|milli|centi)?"
                                   r"lit", re.I)),
    ("pressure", re.compile(r"mm ?hg|cm ?h2o|mercury|of water|kpa", re.I)),
    ("rate", re.compile(r"^(bpm|/min|per min|beats|breaths|insp)|per minute|/min$", re.I)),
    ("percent", re.compile(r"^%$|percent", re.I)),
    ("temperature", re.compile(r"°|deg(ree)? ?(c|f)|celsius|fahrenheit", re.I)),
    ("unitless", re.compile(r"^(units?|unitless|ratio|score|\{ratio\}|no unit)$", re.I)),
]
_UNITLESS_TERM = re.compile(r"\b(ph|ratio|index|score|inr)\b", re.I)


def unit_dimension(unit: str | None, term: str = "") -> str | None:
    """The dimension of a unit, or None if unknown. A criterion with no unit on a unitless
    quantity (pH, a ratio, an index, a score, INR) is unitless."""
    u = " ".join((unit or "").lower().split())
    if not u:
        return "unitless" if _UNITLESS_TERM.search(term or "") else None
    return next((name for name, rx in _DIMENSIONS if rx.search(u)), None)


def _recorded_unit(con, ids: list[int], descendants: bool) -> str | None:
    """The most common recorded unit of a measurement set (unit concept, else source text)."""
    sql = f"""
SELECT lower(trim(coalesce(u.concept_name, r.unit_source_value))) AS unit, count(*) AS n
FROM measurement r LEFT JOIN concept u ON u.concept_id = r.unit_concept_id
WHERE {_in_set('r.measurement_concept_id', ids, descendants)} AND r.value_as_number IS NOT NULL
GROUP BY 1 ORDER BY n DESC LIMIT 1"""
    try:
        row = con.execute(sql).fetchone()
    except Exception:  # noqa: BLE001 - a table without unit columns: no unit known
        return None
    return row[0] if row and row[0] else None


def _thresholds(protocol: TargetTrialProtocol) -> dict[str, tuple[str | None, str]]:
    """Eligibility set key -> (the criterion's unit, the concept's name), for measurement
    concepts with a numeric threshold."""
    out = {}
    for crit in protocol.eligibility:
        for atom in crit.atoms:
            v = atom.value
            if v is None or (v.value is None and v.upper is None):
                continue
            for c in atom.concepts:
                if Domain(c.domain) == Domain.MEASUREMENT:
                    out[concept_key(crit, c.name)] = (v.unit, c.name)
    return out


def _unit_check(con, book: ConceptSetBook, protocol: TargetTrialProtocol) -> list[str]:
    notes = []
    for key, (unit, term) in _thresholds(protocol).items():
        s = next((x for x in book.sets if x.key == key), None)
        if s is None or not s.concept_ids or s.status != "proposed":
            continue
        want = unit_dimension(unit, term)
        got_unit = _recorded_unit(con, s.concept_ids, s.include_descendants)
        got = unit_dimension(got_unit) if got_unit else None
        if want is None or got is None or want == got:
            continue
        factors = unit_factors(unit, term) or {}
        if got_unit in factors:
            continue  # the compiler converts this unit exactly
        s.note = "; ".join(x for x in (s.note, (
            f"data-v3 A4: recorded in '{got_unit}' ({got}), the criterion is "
            f"{unit or 'unitless'} ({want}): a different quantity, left unmapped")) if x)
        s.concept_ids, s.status = [], "no_match"
        notes.append(f"`{key}`: {s.note}; criteria that use it are not compiled")
    return notes


def _pick(con, s: ConceptSet, cache: dict) -> tuple[list[int], str] | None:
    """data-v2's choice for one set: the top candidate with records, else a name-matched
    candidate with records, else in-use concepts that match the name."""
    dom = Domain(s.domain)
    counts = _records(con, {s.key: [c.concept_id for c in s.candidates]}, dom)
    top = s.candidates[0] if s.candidates else None
    if top is not None and counts.get(top.concept_id, 0) > 0:
        return [top.concept_id], f"{top.concept_id} {top.concept_name}"
    have = [c for c in s.candidates if counts.get(c.concept_id, 0) > 0
            and name_match(s.concept_name, c.concept_name) > 0]  # fmt: skip
    if have:
        best = max(have, key=lambda c: (counts[c.concept_id], -s.candidates.index(c)))
        return [best.concept_id], f"{best.concept_id} {best.concept_name} (name match)"
    return _from_data(con, s, cache)


def _search(con, term: str, domain: Domain, protocol: TargetTrialProtocol) -> list:
    from agentic_tte.omop.abbreviations import merged
    from agentic_tte.omop.vocab import search

    return search(con, term, domain.value, limit=5, abbreviations=merged(protocol, None))


def _ratio_parts(con, book: ConceptSetBook, protocol: TargetTrialProtocol) -> list[str]:
    notes, cache = [], {}
    for s in list(book.sets):
        parts = split_ratio(s.concept_name) if s.scope == "eligibility" else None
        if parts is None or Domain(s.domain) != Domain.MEASUREMENT or s.concept_ids:
            continue
        chosen = []
        for role, term in zip(("numerator", "denominator"), parts, strict=True):
            sub = ConceptSet(key=f"{s.key}#{role}", scope="eligibility",
                             criterion_text=s.criterion_text, concept_name=term,
                             domain=Domain.MEASUREMENT.value,
                             candidates=_search(con, term, Domain.MEASUREMENT, protocol))
            got = _pick(con, sub, cache)
            if got is None:
                break
            sub.concept_ids, sub.status = got[0], "proposed"
            sub.note = f"data-v3 A1: {role} of '{s.concept_name}': {got[1].split(';')[0]}"
            chosen.append(sub)
        if len(chosen) < 2:
            notes.append(f"`{s.key}`: data-v3 A1: a ratio, but '{parts[len(chosen)]}' has no "
                         "concept in use; not compiled")  # fmt: skip
            continue
        book.sets = [x for x in book.sets if x.key not in {c.key for c in chosen}] + chosen
        s.note = "; ".join(x for x in (s.note, "data-v3 A1: computed from its two parts") if x)
        notes += [f"`{c.key}`: {c.note}" for c in chosen]
    return notes


_COMPOSITE_HEAD = re.compile(r"^(?:a |the )?composite (?:of |criteria of |outcome of |endpoint "
                             r"of |end ?point of )?", re.I)


def composite_parts(name: str) -> list[str] | None:
    """The components of a composite outcome name ("death or rehospitalization for heart
    failure"), or None for a single event or a name that does not split cleanly."""
    if _death_only(name, v2=True):  # A3 is data-v3 only
        return None
    text = _COMPOSITE_HEAD.sub("", name.strip())
    for sep in (r"\s+and/or\s+", r"\s*,\s*(?:or\s+)?|\s+or\s+", r"\s+and\s+"):
        parts = [p.strip(" .;") for p in re.split(sep, text, flags=re.I) if p.strip(" .;")]
        if len(parts) > 1:
            break
    else:
        return None
    if any(not re.search(r"[a-z]{3}", cnorm(p)) for p in parts):
        return None  # a fragment ("3 or 4"): the name does not split into events
    return parts


_SOFA_SCORE = re.compile(r"\bsofa\b", re.I)
_THRESHOLD = re.compile(r"(>=|≥|>|at least |of |score )?\s*(\d+)")


def sofa_threshold(text: str) -> int | None:
    """An outcome component defined by a SOFA organ score ("organ failure defined as a SOFA
    score of 3 or 4", "SOFA >= 3", "SOFA > 2"): the lowest organ score that counts (1 to 4).
    None if the text does not name SOFA, gives no number, or names a total above 4."""
    m = _SOFA_SCORE.search(text)
    if m is None:
        return None
    found = []
    for op, n in _THRESHOLD.findall(text[m.end():]):
        v = int(n) + (1 if op == ">" else 0)
        found.append(v)
    if not found or min(found) < 1 or min(found) > 4 or max(found) > 4:
        return None
    return min(found)


def _outcome_key(name: str, i: int, part: str, domain: Domain) -> str:
    return f"O:{name}#{i}:{domain.value}:{part}"


def _composite_parts(con, book: ConceptSetBook, protocol: TargetTrialProtocol) -> list[str]:
    primary = next((o for o in protocol.outcomes if o.primary), None)
    parts = composite_parts(primary.name) if primary and primary.concept is None else None
    if not parts:
        return []
    notes, cache = [f"data-v3 A3: '{primary.name}' is a composite of: {'; '.join(parts)}"], {}
    for i, part in enumerate(parts, 1):
        if _death_only(part, v2=True):
            notes.append(f"A3 component {i} '{part}': death (death table)")
            continue
        if (k := sofa_threshold(part)) is not None:
            notes.append(f"A3 component {i} '{part}': organ failure, the first time any SOFA "
                         f"organ score reaches {k} after time zero (the SOFA build, item 39)")
            continue
        found = None
        for dom in (Domain.CONDITION, Domain.PROCEDURE, Domain.OBSERVATION):
            sub = ConceptSet(key=_outcome_key(primary.name, i, part, dom), scope="outcome",
                             criterion_text=primary.name, concept_name=part, domain=dom.value,
                             candidates=_search(con, part, dom, protocol))  # fmt: skip
            got = _pick(con, sub, cache)
            if got is not None:
                sub.concept_ids, sub.status = got[0], "proposed"
                sub.note = f"data-v3 A3: component {i}: {dom.value} {got[1].split(';')[0]}"
                found = sub
                break
        if found is None:
            notes.append(f"A3 component {i} '{part}': no concept in use; the outcome is not "
                         "defined and the trial fails as before")
            continue
        book.sets = [x for x in book.sets if x.key != found.key] + [found]
        notes.append(f"`{found.key}`: {found.note}")
    return notes


# --- time zero ----------------------------------------------------------------------------------


_FRACTION = re.compile(r"fraction|\bfio2\b", re.I)


def _v2_spec(protocol: TargetTrialProtocol, sets: dict[str, list[int]],
             notes: list[str]) -> dict:  # fmt: skip
    """compiler-v2 additions to the spec from data-v3's sets: ratios (A1), the composite
    outcome (A3)."""
    out: dict = {"version": "v2", "ratios": {}}
    for key, ids in sets.items():
        if not key.endswith("#numerator") or not ids:
            continue
        base = key[: -len("#numerator")]
        den = sets.get(base + "#denominator")
        parts = split_ratio(base.split(":", 1)[1])
        if not den or parts is None:
            continue
        out["ratios"][base] = {"numerator": ids, "denominator": den,
                               "denominator_percent": bool(_FRACTION.search(parts[1])),
                               "note": f"data-v3 A1: {parts[0]} / {parts[1]}"}  # fmt: skip
        notes.append(f"{base}: ratio of its two measurements (A1)")
    primary = next((o for o in protocol.outcomes if o.primary), None)
    parts = composite_parts(primary.name) if primary and primary.concept is None else None
    if parts:
        events, death, missing, organ = [], False, [], None
        for i, part in enumerate(parts, 1):
            if _death_only(part, v2=True):
                death = True
                continue
            if (k := sofa_threshold(part)) is not None:
                organ = k if organ is None else min(organ, k)
                continue
            key = next((k for k in sets if k.startswith(f"O:{primary.name}#{i}:")
                        and sets[k]), None)  # fmt: skip
            if key is None:
                missing.append(part)
                continue
            ids, dom = sets[key], key[len(f"O:{primary.name}#{i}:"):].split(":", 1)[0]
            events.append({"domain": dom, "concept_ids": ids, "occurrence": "first",
                           "note": f"A3 component {i}: {part}"})  # fmt: skip
        if missing:
            notes.append(f"A3: '{primary.name}' not defined: no concepts for "
                         f"{'; '.join(missing)}; the trial fails as before")  # fmt: skip
        else:
            out["outcome"] = {"events": events, "death": death, "sofa_organ": organ,
                              "note": f"data-v3 A3: composite of {'; '.join(parts)}"}
            notes.append(f"A3: '{primary.name}' as the first of its {len(parts)} components")
    return out


def time_zero_spec(protocol: TargetTrialProtocol, sets: dict[str, list[int]],
                   version: str = "v1") -> tuple[dict, AutonomyNotes]:  # fmt: skip
    """A compile spec (time zero, the events it waits for, anchors) from the protocol and the
    approved concept sets (key -> IDs), by rules tz-v1. ``version="v2"`` adds compiler-v2's
    ratios and composite outcome from data-v3's sets (SCORING item 39)."""
    icu = bool(_ICU_WORDS.search(protocol.model_dump_json()))
    base = ICU_VISIT if icu else INPATIENT_VISIT
    notes = [f"time zero starts at the first {'ICU admission' if icu else 'inpatient visit'} "
             f"(Visit {base})"]  # fmt: skip
    treatment = {i for k, v in sets.items() if k.startswith("T:") for i in v}
    after: list[dict] = []
    for crit in protocol.eligibility:
        if crit.kind != "inclusion" or not crit.emulable:
            continue
        either = len(crit.atoms) > 1 and crit.atom_logic == "any"
        found = []  # (domain, concepts, value)
        for atom in crit.atoms:
            t = atom.temporal
            if atom.negated or (t is not None and (str(t.relation) in _LOOK_AHEAD or (
                    cnorm(t.anchor) not in T0_ALIASES and cnorm(t.anchor) != "time zero"))):
                continue  # fmt: skip
            doms = {Domain(c.domain) for c in atom.concepts}
            if len(doms) != 1 or (dom := doms.pop()) not in _EVENT_DOMAINS:
                continue
            numeric = atom.value is not None and atom.value.value is not None
            if (dom == Domain.MEASUREMENT) != numeric or (atom.value and not numeric):
                continue  # measurements need a threshold; other events no value
            if either and dom == Domain.MEASUREMENT:
                continue  # an alternative condition, read at time zero
            if either or atom.concept_logic == "any" or len(atom.concepts) == 1:
                found.append((dom, list(atom.concepts), atom.value if numeric else None))
            else:
                found += [(dom, [c], None) for c in atom.concepts]
        if either:  # the first of the alternatives, one event per domain
            merged: dict[Domain, list] = {}
            for dom, concepts, _ in found:
                merged.setdefault(dom, []).extend(concepts)
            if len(merged) > 1:
                notes.append(f"{crit.id}: alternatives in several domains, not a time-zero event")
                continue
            found = [(dom, concepts, None) for dom, concepts in merged.items()]
        for dom, group, v in found:
            ids = sorted({i for c in group for i in sets.get(concept_key(crit, c.name), [])})
            names = ", ".join(c.name for c in group)
            if not ids:
                notes.append(f"{crit.id} ({names}): no approved concept set, not used")
                continue
            if set(ids) & treatment:
                notes.append(f"{crit.id} ({names}): a treatment drug, not used")
                continue
            after.append({"domain": dom.value, "concept_ids": ids, "occurrence": "first",
                          "note": f"{crit.id}: {names}",
                          "value": v.model_dump(mode="json") if v else None})  # fmt: skip
            notes.append(f"time zero waits for {crit.id} ({names}"
                         + (f" {v.comparator} {v.value:g}{' ' + v.unit if v.unit else ''}"
                            if v else "") + ")")  # fmt: skip
    if not after:
        notes.append("no time-stamped inclusion event: time zero is the admission itself")
    anchors = {}
    for name in spec_template(protocol)["anchors"]:
        n = cnorm(name)
        event = next((e for e in after if e["value"] is None and set(n.split()) & {
            w for w in cnorm(e["note"].split(": ", 1)[1]).split() if len(w) >= 4}), None)
        if event is not None:
            anchors[name] = {**{k: event[k] for k in ("domain", "concept_ids")},
                             "occurrence": "last", "note": f"tz-v1: {event['note']}"}
            notes.append(f"anchor '{name}': the last {event['note']} up to time zero")
            continue
        cid = (ICU_VISIT if re.search(r"\b(icu|intensive care)\b", n) else INPATIENT_VISIT
               if re.search(r"\b(admission|admitted|hospitali[sz]ation|hospital)\b", n)
               else None)  # fmt: skip
        if cid is None:
            notes.append(f"anchor '{name}': no rule; criteria that use it are not compiled")
            continue
        anchors[name] = {"domain": "Visit", "concept_ids": [cid], "occurrence": "last",
                         "note": f"tz-v1: {'ICU' if cid == ICU_VISIT else 'hospital'} admission"}
        notes.append(f"anchor '{name}': the last {'ICU' if cid == ICU_VISIT else 'hospital'} "
                     "admission up to time zero")
    spec = {"time_zero": {"domain": "Visit", "concept_ids": [base], "occurrence": "first",
                          "note": f"{TZ_RULES}: {'ICU admission' if icu else 'inpatient visit'}"},
            "time_zero_after": after, "time_zero_window": {"amount": 72, "unit": "hour"},
            "anchors": anchors, "measurement_lookback": {"amount": 24, "unit": "hour"},
            "strict": False}  # fmt: skip
    if version == "v2":
        spec |= _v2_spec(protocol, sets, notes)
    return spec, AutonomyNotes(rules=TZ_RULES, notes=notes)
