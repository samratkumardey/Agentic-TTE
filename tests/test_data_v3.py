"""data-v3 (SCORING item 39, A1, A3, A4): ratio parts, composite outcome parts and the unit
check, on a small vocabulary with records; then through compiler-v2. data-v2 is unchanged."""

import pandas as pd

from agentic_tte.agents.autonomy import (
    choose_in_data,
    composite_parts,
    time_zero_spec,
    unit_dimension,
)
from agentic_tte.omop.compiler import CompileSpec, compile_protocol
from agentic_tte.omop.concept_sets import ConceptSet, ConceptSetBook
from agentic_tte.protocol import (
    ConceptRef,
    Criterion,
    CriterionAtom,
    Duration,
    Outcome,
    TargetTrialProtocol,
    ValueConstraint,
)
from agentic_tte.synth import omop as so
from tests.test_autonomy import cand

T = pd.Timestamp("2020-01-01 08:00")
PAO2, FIO2, KIDNEY, PHOS, LACT, CREAT, ICU = 10, 11, 12, 13, 14, 15, 32037


def _db():
    names = {PAO2: ("PaO2 arterial blood", "Measurement"),
             FIO2: ("FiO2 inspired oxygen fraction", "Measurement"),
             KIDNEY: ("Kidney failure", "Condition"),
             PHOS: ("Phosphate [Mass/volume] in Serum", "Measurement"),
             LACT: ("Lactate [Moles/volume] in Blood", "Measurement"),
             CREAT: ("Creatinine [Mass/volume] in Serum", "Measurement"),
             ICU: ("Intensive Care", "Visit"), 9201: ("Inpatient Visit", "Visit")}
    concept = pd.DataFrame([{"concept_id": i, "concept_name": n, "domain_id": d,
                             "vocabulary_id": "LOINC", "concept_class_id": "Lab Test",
                             "standard_concept": "S", "concept_code": str(i),
                             "invalid_reason": None} for i, (n, d) in names.items()])
    m = [(1, PAO2, 80.0, "mmHg"), (1, FIO2, 50.0, "%"), (2, PHOS, 3.1, "mg/dL"),
         (2, LACT, 2.5, "mmol/L"), (3, CREAT, 1.2, "mg/dL")]
    meas = pd.DataFrame([{"person_id": p, "measurement_concept_id": c, "measurement_datetime": T,
                          "measurement_date": T.date(), "value_as_number": v,
                          "unit_concept_id": 0, "unit_source_value": u} for p, c, v, u in m])
    cond = pd.DataFrame([{"person_id": 1, "condition_concept_id": KIDNEY,
                          "condition_start_datetime": T, "condition_start_date": T.date()}])
    empty = lambda cols: pd.DataFrame({c: pd.Series(dtype="int64") for c in cols})  # noqa: E731
    return so.write_duckdb({
        "concept": concept, "measurement": meas, "condition_occurrence": cond,
        "concept_ancestor": empty(["ancestor_concept_id", "descendant_concept_id"]),
        "procedure_occurrence": empty(["person_id", "procedure_concept_id"]),
        "observation": empty(["person_id", "observation_concept_id"]),
        "visit_occurrence": pd.DataFrame([{"person_id": i, "visit_concept_id": ICU,
                                           "visit_start_datetime": T, "visit_start_date": T.date()}
                                          for i in (1, 2, 3)]),
        "visit_detail": pd.DataFrame([{"person_id": 9, "visit_detail_concept_id": 0,
                                       "visit_detail_start_datetime": T,
                                       "visit_detail_start_date": T.date()}])})  # fmt: skip


def _crit(cid, name, op, x, unit=None):
    return Criterion(id=cid, kind="inclusion", text=f"{name} {op} {x}", atoms=[CriterionAtom(
        concepts=[ConceptRef(name=name, domain="Measurement")],
        value=ValueConstraint(comparator=op, value=x, unit=unit))])


def _protocol(outcome="death or kidney failure"):
    return TargetTrialProtocol(
        protocol_id="T",
        eligibility=[_crit("I1", "PaO2 / FiO2", "<", 150), _crit("I2", "pH", "<", 7.2),
                     _crit("I3", "lactate", ">", 2, "mmol/L"),
                     _crit("I4", "creatinine", ">", 300, "µmol/L")],
        outcomes=[Outcome(name=outcome, primary=True, horizon=Duration(amount=28, unit="day"))])


def _book():
    def s(key, name, cid, cname):
        return ConceptSet(key=key, scope="eligibility", criterion_text="", domain="Measurement",
                          concept_name=name, candidates=[cand(cid, cname, "Measurement")]
                          if cid else [], concept_ids=[cid] if cid else [],
                          status="proposed" if cid else "no_match")  # fmt: skip
    return ConceptSetBook(protocol_id="T", protocol_version=1, sets=[
        s("I1:PaO2 / FiO2", "PaO2 / FiO2", None, None),
        # pH name-matched to phosphate (as data-v2 once did): a different quantity
        s("I2:pH", "pH", PHOS, "Phosphate [Mass/volume] in Serum"),
        s("I3:lactate", "lactate", LACT, "Lactate [Moles/volume] in Blood"),
        s("I4:creatinine", "creatinine", CREAT, "Creatinine [Mass/volume] in Serum")])


def test_helpers():
    assert unit_dimension(None, "pH") == "unitless" and unit_dimension("mg/dL") == "mass per volume"
    assert unit_dimension("mmol/L") == unit_dimension("mEq/L") == "amount per volume"
    assert unit_dimension("K/uL") == unit_dimension("per mm3") == "count per volume"
    assert unit_dimension(None, "lactate") is None  # no unit, not unitless: never rejected
    assert composite_parts("death or kidney failure") == ["death", "kidney failure"]
    assert composite_parts("death, dialysis or persistent renal dysfunction") == [
        "death", "dialysis", "persistent renal dysfunction"]
    assert composite_parts("28-day mortality") is None
    assert composite_parts("organ failure defined as a SOFA score of 3 or 4") is None


def test_data_v2_is_unchanged():
    con, p = _db(), _protocol()
    v2, notes = choose_in_data(con, _book(), p)
    assert notes.rules == "data-v2"
    assert v2.get("I2:pH").concept_ids == [PHOS]  # data-v2 keeps the name match
    assert not any("#" in s.key for s in v2.sets)


def test_data_v3_units_ratios_and_composites_through_compiler_v2():
    con, p = _db(), _protocol()
    book, notes = choose_in_data(con, _book(), p, rules="data-v3")
    assert notes.rules == "data-v3"
    # A4: pH against a mg/dL phosphate is rejected; lactate (same dimension) and creatinine
    # (converted exactly by the compiler) are kept
    assert book.get("I2:pH").status == "no_match" and "A4" in book.get("I2:pH").note
    assert book.get("I3:lactate").concept_ids == [LACT]
    assert book.get("I4:creatinine").concept_ids == [CREAT]
    # A1: the ratio's two parts
    assert book.get("I1:PaO2 / FiO2#numerator").concept_ids == [PAO2]
    assert book.get("I1:PaO2 / FiO2#denominator").concept_ids == [FIO2]
    # A3: the composite's non-death component
    comp = [s for s in book.sets if s.key.startswith("O:death or kidney failure#2:")]
    assert len(comp) == 1 and comp[0].concept_ids == [KIDNEY]

    sets = {s.key: s.concept_ids for s in book.sets if s.concept_ids}
    spec, tz = time_zero_spec(p, sets, version="v2")
    assert spec["version"] == "v2"
    r = spec["ratios"]["I1:PaO2 / FiO2"]
    assert r["numerator"] == [PAO2] and r["denominator"] == [FIO2] and r["denominator_percent"]
    assert spec["outcome"]["death"] and spec["outcome"]["events"][0]["concept_ids"] == [KIDNEY]
    assert spec["outcome"]["events"][0]["domain"] == "Condition"
    cc = compile_protocol(p, CompileSpec(**spec | {"concept_sets": sets}))
    assert cc.criteria[0].status == "compiled", cc.criteria[0].reasons  # the ratio
    assert cc.criteria[1].status == "not_compiled"  # pH: unmapped, reported
    # v1's spec has neither
    spec1, _ = time_zero_spec(p, sets)
    assert "ratios" not in spec1 and "outcome" not in spec1


def test_a3_fails_as_before_when_a_component_has_no_concept():
    con, p = _db(), _protocol("death or unicorn syndrome")
    book, notes = choose_in_data(con, _book(), p, rules="data-v3")
    assert any("no concept in use" in n for n in notes.notes)
    sets = {s.key: s.concept_ids for s in book.sets if s.concept_ids}
    spec, tz = time_zero_spec(p, sets, version="v2")
    assert "outcome" not in spec
    assert any("fails as before" in n for n in tz.notes)


def test_composite_note_names_the_chosen_concept(monkeypatch):
    """The data rule's fallback (an in-use concept matching the name) is named in full."""
    from agentic_tte.agents import autonomy

    text = ("data rule: no vocabulary candidate matching 'kidney failure' has records; in use "
            f"and matching the name: {KIDNEY} Acute kidney failure (<11)")
    monkeypatch.setattr(autonomy, "_pick", lambda con, s, cache: ([KIDNEY], text))
    book, _ = choose_in_data(_db(), _book(), _protocol(), rules="data-v3")
    comp = [s for s in book.sets if s.key.startswith("O:death or kidney failure#2:")]
    assert f"{KIDNEY} Acute kidney failure" in comp[0].note
