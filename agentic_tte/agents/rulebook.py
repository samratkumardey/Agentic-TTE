"""The secondary arm's rule book, ``rulebook-v1`` (eval/SCORING.md item 38).

Each review stage gets a rule-written answer and a list of flags. With no flag, the answer is
used as it is and labelled with the rules (``auto: "rule"``). With flags, the run pauses: the
user answers the flagged items, starting from the rule-written answer, and gives a reason for
each flag; both are recorded. Nothing here reads an outcome, a count by arm or an estimate:
the design rules read the protocol, the concept rules the vocabulary and whole-database
aggregates.

Fixed rules, no LLM. A change is ``rulebook-v2`` in a new SCORING item (item 38).

``rulebook-v2`` (``rules="rulebook-v2"``, pipeline v2, SCORING item 39) is rulebook-v1 with:
- RB-C1 from data-v3's choices (A1 ratio parts, A3 composite parts, A4 unit check);
- RB-D5-v2: a composite primary outcome is defined by A3 (the first of its component events)
  when every component has concepts, and the trial fails otherwise; the components are chosen
  by data-v3's rule, so neither the whole composite nor its components are flagged (RB-C2);
- a ratio criterion whose two parts data-v3 found is compiled by A1 and is not flagged (RB-C3).
Everything else is rulebook-v1's."""

from __future__ import annotations

import re
from typing import Literal

from pydantic import BaseModel, Field

from agentic_tte.protocol import TargetTrialProtocol
from agentic_tte.protocol.models import Domain

RULES_VERSION = "rulebook-v1"
RULES_VERSION_V2 = "rulebook-v2"
REVIEWER = f"{RULES_VERSION} (investigator review following rules; SCORING.md item 38)"


def _reviewer(rules: str) -> str:
    if rules == RULES_VERSION:
        return REVIEWER
    if rules == RULES_VERSION_V2:
        return f"{rules} (investigator review following rules; SCORING.md items 38 and 39)"
    raise ValueError(f"unknown rule book {rules!r}")
_NULL = re.compile(r"\b(placebo|control|usual care|standard care|standard of care|sham|"
                   r"vehicle|no intervention)\b|^no\b", re.I)  # fmt: skip
# data-v2 notes that mean the set is not the drafted concept (item 34): a name match, a
# concept found in use in the data, or nothing at all.
_NOT_DRAFTED = ("has no records;", "in use and matching the name", "no vocabulary candidate",
                "the data barely record it")  # fmt: skip


class Flag(BaseModel):
    id: str  # "RB-C2:T:B:colloids": the rule and what it is about
    rule: str
    target: str
    why: str


class RuleAnswer(BaseModel):
    stage: Literal["design", "concepts", "gate", "signoff"]
    answer: dict
    flags: list[Flag] = Field(default_factory=list)
    notes: list[str] = Field(default_factory=list)  # what the rules did
    rules: str = RULES_VERSION

    def to_markdown(self) -> str:
        lines = [f"## Rule book ({self.rules}): {self.stage} review", ""]
        lines += [f"- {n}" for n in self.notes] or ["- nothing to change"]
        if self.flags:
            lines += ["", "**Flagged for the user** (answer each, with a reason, in "
                          "rulebook.json):", ""]  # fmt: skip
            lines += [f"- `{f.id}` ({f.rule}, {f.target}): {f.why}" for f in self.flags]
        return "\n".join(lines) + "\n"


def _words(text: str) -> set[str]:
    return {w for w in re.findall(r"[a-z0-9]+", text.lower()) if len(w) >= 4}


def disease_defining(protocol: TargetTrialProtocol, crit_id: str) -> bool:
    """An inclusion criterion that names one of the registry's conditions (RB-D3, RB-C3):
    a content word of a condition appears in the criterion's text or concept names."""
    crit = next((c for c in protocol.eligibility if c.id == crit_id), None)
    if crit is None or crit.kind != "inclusion":
        return False
    from agentic_tte.agents.autonomy import name_match

    text = " ".join([crit.text, *(c.name for a in crit.atoms for c in a.concepts)])
    have = _words(text)
    return any((_words(cond) and _words(cond) <= have) or name_match(cond, text) > 0
               for cond in protocol.source.conditions)


# --- design review --------------------------------------------------------------------------

def _d3_edits(crit: dict) -> list[tuple[str, str]]:
    """RB-D3, the fixed order: drop a value the compiler cannot read, turn a cumulative
    duration into a window before time zero, drop an atom that needs records after time zero."""
    from agentic_tte.omop.compiler import T0_ALIASES, _norm, design_problem
    from agentic_tte.protocol.models import Criterion

    c = Criterion.model_validate(crit)
    edits = []
    for i, a in enumerate(c.atoms, 1):
        t0 = a.temporal is None or _norm(a.temporal.anchor) in T0_ALIASES
        why = design_problem(c, a, anchor_is_t0=t0) or ""
        target = f"{c.id}.{i}"
        if "value" in why or "qualitative" in why or "baseline value" in why:
            edits.append(("no-value", target))
        elif "cumulative duration" in why:
            edits.append(("window", f"{target}=before"))
        elif "look-ahead" in why and len(c.atoms) > 1:
            edits.append(("drop-atom", target))
    return edits


def design(protocol: TargetTrialProtocol, *, repair: dict | None = None,
           failed_checks: list[str] = (), balance_confounders: list | None = None,
           rules: str = RULES_VERSION) -> RuleAnswer:  # fmt: skip
    """RB-D1 to RB-D7 on the protocol at design review."""
    from agentic_tte.graph.answers import compile_problems, edit_criteria

    notes: list[str] = []
    flags: list[Flag] = []
    answer: dict = {"reviewer": _reviewer(rules), "confounders": None, "changes": {}}
    if balance_confounders is not None and not failed_checks:  # RB-D6: the balance advice
        answer["confounders"] = balance_confounders
        answer["note"] = "RB-D6: the Clinician's balance advice applied"
        notes.append("RB-D6: the Clinician's balance advice applied (labelled)")
        return RuleAnswer(stage="design", answer=answer, notes=notes, rules=rules)

    arms = protocol.treatment_strategies
    n_t, n_c = sum(not a.is_comparator for a in arms), sum(a.is_comparator for a in arms)
    if (n_t, n_c) != (1, 1):  # RB-D1: the Repair agent could not decide the arms
        flags.append(Flag(id="RB-D1:arms", rule="RB-D1", target="arms",
                          why=f"{n_t} treatment and {n_c} comparator arms after the Repair "
                              "agent; name the treatment and comparator from the registry "
                              "arms and the published contrast (`replay design-answer "
                              "--treatment`, `--drop-arm`)"))  # fmt: skip
    notes.append(f"RB-D1: arms as the Repair agent left them ({n_t} treatment, {n_c} "
                 "comparator)")
    if repair and repair.get("flagged"):
        notes += [f"Repair agent flag (shown, no rule needed): {f}" for f in repair["flagged"]]
    notes.append("RB-D2: time zero by tz-v1 and the Repair agent's grace period "
                 "(checked at concept review)")

    crit = protocol.model_dump(mode="json")["eligibility"]
    edits = []
    for c in crit:
        if c["kind"] == "inclusion":
            edits += _d3_edits(c)
    if edits:
        crit, done = edit_criteria(crit, edits)
        answer["changes"]["eligibility"] = crit
        notes += [f"RB-D3: {d}" for d in done]
    for kind, cid, why in compile_problems(crit):
        base = cid.split(".")[0]
        if kind == "inclusion" and disease_defining(protocol, base):
            flags.append(Flag(id=f"RB-D3:{base}", rule="RB-D3", target=base,
                              why=f"defines the trial's population and does not compile "
                                  f"({why}): write a compilable definition from the "
                                  "publication's own definition, or leave it reported as not "
                                  "compiled"))  # fmt: skip
        else:
            notes.append(f"RB-D3/D4: {kind} {cid} does not compile ({why}); reported, not "
                         "applied")
    if rules == RULES_VERSION_V2:
        notes.append("RB-D5-v2: the primary outcome as drafted; a composite is the first of its "
                     "component events when every component has concepts (A3), otherwise it "
                     "fails the trial in this arm, as does an outcome with no concept")
    else:
        notes.append("RB-D5: the primary outcome as drafted (a composite or an outcome with no "
                     "concept fails the trial in this arm)")
    notes.append("RB-D6: the Clinician v4 confounders as proposed")
    flagged_checks = {f.rule for f in flags}
    for check in failed_checks:  # RB-D7: a failed audit that no rule above answered
        if edits or "RB-D1" in flagged_checks:
            notes.append(f"RB-D7: audit check {check} answered by the edits above")
        else:
            flags.append(Flag(id=f"RB-D7:{check}", rule="RB-D7", target=check,
                              why="a failed Protocol Audit check no rule covers: fix the design "
                                  "or override it with a written reason"))  # fmt: skip
    if not answer["changes"]:
        del answer["changes"]
    return RuleAnswer(stage="design", answer=answer, flags=flags, notes=notes, rules=rules)


# --- concept review -------------------------------------------------------------------------

def _null_arm(name: str) -> bool:
    return bool(_NULL.search(name.strip()))


def _data_unit(con, ids: list[int]) -> str | None:
    """The unit most measurement records of these concepts carry (whole database)."""
    from agentic_tte.omop.compiler import _in_set

    row = con.execute(f"""
SELECT lower(trim(coalesce(u.concept_name, r.unit_source_value))) AS unit, count(*) AS n
FROM measurement r LEFT JOIN concept u ON u.concept_id = r.unit_concept_id
WHERE {_in_set('r.measurement_concept_id', ids, False)} GROUP BY 1 ORDER BY 2 DESC LIMIT 1
""").fetchone()  # fmt: skip
    return row[0] if row and row[0] else None


def _unit_ok(threshold: str, data: str, analyte: str) -> bool:
    from agentic_tte.omop.compiler import unit_factors

    t, d = (" ".join(x.lower().replace("µ", "u").replace("μ", "u").split())
            for x in (threshold, data))  # fmt: skip
    if t == d:
        return True
    factors = unit_factors(threshold, analyte) or {}
    return d in {k.lower() for k in factors}


def concepts(con, protocol: TargetTrialProtocol, book, template: dict,
             rules: str = RULES_VERSION) -> RuleAnswer:  # fmt: skip
    """RB-C1 to RB-C5 and RB-D2's check, from data-v2's choices (``book``, after
    ``choose_in_data``; data-v3's with rulebook-v2) and the review's decisions template."""
    from agentic_tte.agents.autonomy import _ICU_WORDS, ICU_VISIT, INPATIENT_VISIT, _persons
    from agentic_tte.omop.gate import concept_key

    v2 = rules == RULES_VERSION_V2
    reviewer = _reviewer(rules)
    data = "data-v3" if v2 else "data-v2"
    notes = [f"RB-C1: {data}'s choices (item {39 if v2 else 34}), as in the autonomous arm"]
    keys = {s.key for s in book.sets if s.concept_ids}
    composite = {k.split("#", 1)[0] for k in keys if k.startswith("O:") and "#" in k}
    ratio = {k.rsplit("#", 1)[0] for k in keys if k.endswith("#numerator")
             and f"{k.rsplit('#', 1)[0]}#denominator" in keys}  # fmt: skip
    flags: list[Flag] = []
    decisions = {}
    for key, d in template["decisions"].items():
        if d["action"] == "approve":
            decisions[key] = {"action": "approve", "concept_ids": d["concept_ids"],
                              "note": f"RB-C1: {data}'s choice"}
        elif d["action"] == "surrogate":
            decisions[key] = {"action": "unmappable", "note": "RB-C5: the Clinician's "
                              "surrogate is not kept unless the user accepts it"}
            flags.append(Flag(id=f"RB-C5:{key}", rule="RB-C5", target=key,
                              why="the Clinician proposed a surrogate: keep it only if it "
                                  "denotes the same exposure or event (RB-C2's test), with a "
                                  "reason"))  # fmt: skip
        else:
            decisions[key] = {"action": "unmappable", "note": "RB-C1: no concept in the data"}
    for s in book.sets:
        drafted = not any(m in (s.note or "") for m in _NOT_DRAFTED)
        if v2 and s.scope == "outcome" and s.key.split("#", 1)[0] in composite:
            continue  # RB-D5-v2: the composite and its parts are decided by A3
        if v2 and s.scope == "eligibility" and s.key in ratio:
            continue  # A1: compiled from its two parts
        if s.scope in ("treatment", "outcome"):
            component = s.key.split(":")[-1]
            if s.scope == "treatment" and _null_arm(component):
                continue  # a placebo or usual-care component needs no concept
            if s.status == "no_match" or not drafted:
                flags.append(Flag(id=f"RB-C2:{s.key}", rule="RB-C2", target=s.key,
                                  why=(s.note or "no concept") + ": keep, remove or replace "
                                      "with standard concepts for the same exposure or event "
                                      "(`concepts counts`, `concepts decide`), or the trial "
                                      "fails"))  # fmt: skip
        elif s.scope == "eligibility":
            cid = s.key.split(":", 1)[0]
            if s.status == "no_match" and disease_defining(protocol, cid):
                flags.append(Flag(id=f"RB-C3:{s.key}", rule="RB-C3", target=s.key,
                                  why=(s.note or "no concept") + ": this inclusion defines the "
                                      "population; answer as RB-C2"))  # fmt: skip
    # RB-C4: thresholds in a unit the data do not record, with no exact conversion.
    by_key = {s.key: s for s in book.sets}
    for crit in protocol.eligibility:
        for atom in crit.atoms:
            v = atom.value
            if v is None or v.value is None or not v.unit:
                continue
            for c in atom.concepts:
                s = by_key.get(concept_key(crit, c.name))
                if s is None or Domain(s.domain) != Domain.MEASUREMENT or not s.concept_ids:
                    continue
                unit = _data_unit(con, s.concept_ids)
                if unit and not _unit_ok(v.unit, unit, c.name):
                    flags.append(Flag(id=f"RB-C4:{s.key}", rule="RB-C4", target=s.key,
                                      why=f"threshold in '{v.unit}', the data record "
                                          f"'{unit}', no exact conversion: write it in the "
                                          "data's unit by an exact conversion, or drop the "
                                          "threshold"))  # fmt: skip
    # RB-D2: the time-zero admission must have records.
    icu = bool(_ICU_WORDS.search(protocol.model_dump_json()))
    base = ICU_VISIT if icu else INPATIENT_VISIT
    if _persons(con, [base], Domain.VISIT, False) == 0:
        flags.append(Flag(id="RB-D2:time zero", rule="RB-D2", target="time zero",
                          why=f"no one has the time-zero admission (Visit {base}): name the "
                              "trial's enrolment event as recorded in OMOP, or the trial "
                              "fails"))  # fmt: skip
    notes.append("RB-D2: time zero by tz-v1" + (" (flagged)" if any(
        f.rule == "RB-D2" for f in flags) else ""))  # fmt: skip
    if v2 and composite:
        notes.append("RB-D5-v2: composite outcome(s) " + ", ".join(sorted(composite))
                     + " defined by A3 from data-v3's component choices (not flagged)")
    if v2 and ratio:
        notes.append("RB-C3/A1: ratio criteria " + ", ".join(sorted(ratio))
                     + " compiled from their two parts (not flagged)")
    answer = {"decisions": {"reviewer": reviewer, "decisions": decisions}, "spec": None}
    return RuleAnswer(stage="concepts", answer=answer, flags=flags, notes=notes, rules=rules)


# --- gate and sign-off ----------------------------------------------------------------------

def gate(rules: str = RULES_VERSION) -> RuleAnswer:
    return RuleAnswer(stage="gate", answer={"proceed": True, "reviewer": _reviewer(rules),
                                            "note": "G: amber proceeds; limitations listed"},
                      notes=["G: amber proceeds with its limitations listed"],
                      rules=rules)  # fmt: skip


REQUIRED_SECTIONS = ("## Reviews", "## Run log", "## Limitations")


def signoff(report: str, rules: str = RULES_VERSION) -> RuleAnswer:
    """RB-S: signed off when the run finished under the rules and the report is complete;
    returned only for a pipeline error (a missing section), never for the estimate."""
    missing = [s for s in REQUIRED_SECTIONS if s not in report]
    if missing:
        return RuleAnswer(stage="signoff", answer={
            "approve": False, "reviewer": _reviewer(rules),
            "note": "RB-S: returned for a pipeline error: missing " + ", ".join(missing)},
            notes=[f"RB-S: report incomplete ({', '.join(missing)})"], rules=rules)  # fmt: skip
    return RuleAnswer(stage="signoff", answer={
        "approve": True, "reviewer": _reviewer(rules),
        "note": f"RB-S: the run finished under {rules} and the report is complete; the "
                "estimate was not read"}, notes=["RB-S: signed off by the rules"],
        rules=rules)  # fmt: skip


def check_reasons(flags: list[dict], reasons: dict) -> list[str]:
    """The flags the user's answer gives no reason for (every flag needs one)."""
    return [f["id"] for f in flags if not str((reasons or {}).get(f["id"]) or "").strip()]
