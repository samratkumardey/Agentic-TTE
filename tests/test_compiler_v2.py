"""compiler-v2 (SCORING item 39, A1-A3) on a hand-built OMOP database; v1 is unchanged."""

import pandas as pd

from agentic_tte.omop.compiler import (
    CompileSpec,
    EventDef,
    OutcomeSpec,
    RatioDef,
    compile_protocol,
    k_of_n,
    split_ratio,
)
from agentic_tte.protocol import (
    ConceptRef,
    Criterion,
    CriterionAtom,
    Duration,
    Outcome,
    TargetTrialProtocol,
    TreatmentComponent,
    TreatmentStrategy,
    ValueConstraint,
)
from agentic_tte.synth import omop as so

T0 = pd.Timestamp("2020-01-10 12:00")
H = pd.Timedelta(hours=1)
PAO2, FIO2, HR, SBP, LAC = 400, 401, 402, 403, 404


def _db():
    ids = [1, 2, 3, 4, 5]
    b = T0 - pd.Timedelta(days=365.25 * 60)
    person = pd.DataFrame([{"person_id": i, "gender_concept_id": 8507, "year_of_birth": b.year,
                            "month_of_birth": b.month, "day_of_birth": b.day,
                            "birth_datetime": b} for i in ids])  # fmt: skip
    op = pd.DataFrame({"person_id": ids,
                       "observation_period_start_date": pd.Timestamp("2019-01-01").date(),
                       "observation_period_end_date": pd.Timestamp("2020-12-31").date()})
    visit = pd.DataFrame([{"person_id": i, "visit_concept_id": 10, "visit_start_datetime": T0,
                           "visit_start_date": T0.date()} for i in ids])  # fmt: skip
    m = [
        # p1: PaO2 80 at -2h, FiO2 0.8 at -3h -> 100 (meets < 150)
        (1, PAO2, T0 - 2 * H, 80.0), (1, FIO2, T0 - 3 * H, 0.8),
        # p2: PaO2 80 at -2h, FiO2 recorded as 40 (%) at -2.5h -> 200 (not met)
        (2, PAO2, T0 - 2 * H, 80.0), (2, FIO2, T0 - 2.5 * H, 40.0),
        # p3: FiO2 is 6 h before the PaO2: outside the 4-hour window, no ratio (not met)
        (3, PAO2, T0 - H, 60.0), (3, FIO2, T0 - 7 * H, 1.0),
        # p4: the denominator comes after the numerator: not used (not met)
        (4, PAO2, T0 - 3 * H, 60.0), (4, FIO2, T0 - 2 * H, 1.0),
        # k of n signs: p1 has HR and SBP, p2 HR only, p5 HR, SBP and lactate
        (1, HR, T0 - H, 120.0), (1, SBP, T0 - H, 85.0),
        (2, HR, T0 - H, 120.0), (2, SBP, T0 - H, 110.0),
        (5, HR, T0 - H, 130.0), (5, SBP, T0 - H, 80.0), (5, LAC, T0 - H, 5.0),
    ]
    meas = pd.DataFrame([{"person_id": p, "measurement_concept_id": c, "measurement_datetime": t,
                          "measurement_date": t.date(), "value_as_number": v}
                         for p, c, t, v in m])  # fmt: skip
    cond = pd.DataFrame([{"person_id": 3, "condition_concept_id": 600,
                          "condition_start_datetime": T0 + 2 * 24 * H,
                          "condition_start_date": (T0 + 2 * 24 * H).date()}])  # fmt: skip
    death = pd.DataFrame([{"person_id": 1, "death_date": (T0 + 5 * 24 * H).date(),
                           "death_datetime": T0 + 5 * 24 * H}])  # fmt: skip
    anc = pd.DataFrame({"ancestor_concept_id": [10], "descendant_concept_id": [10]})
    detail = pd.DataFrame([{"visit_detail_id": 1, "person_id": 99, "visit_detail_concept_id": 0,
                            "visit_detail_start_datetime": T0,
                            "visit_detail_start_date": T0.date()}])  # fmt: skip
    return so.write_duckdb({"person": person, "observation_period": op, "visit_occurrence": visit,
                            "measurement": meas, "condition_occurrence": cond, "death": death,
                            "concept_ancestor": anc, "visit_detail": detail,
                            "drug_exposure": pd.DataFrame([{
                                "person_id": 2, "drug_concept_id": 700,
                                "drug_exposure_start_datetime": T0 + H,
                                "drug_exposure_start_date": T0.date()}])})  # fmt: skip


def _ref(name, dom="Measurement", cid=None):
    return ConceptRef(name=name, domain=dom, omop_concept_id=cid)


def _v(op, x):
    return ValueConstraint(comparator=op, value=x)


def _run(criteria, spec):
    p = TargetTrialProtocol(protocol_id="T", eligibility=criteria)
    cc = compile_protocol(p, spec)
    return cc, _db().execute(cc.cohort_sql).df().set_index("person_id")


def _met(df, col):
    return sorted(df.index[df[col]].tolist())


SPEC = CompileSpec(time_zero=EventDef(domain="Visit", concept_ids=[10]), version="v2")
PF = Criterion(id="I1", kind="inclusion", text="PaO2/FiO2 < 150",
               atoms=[CriterionAtom(concepts=[_ref("PaO2 / FiO2")], value=_v("<", 150))])


def test_parsers():
    assert k_of_n("at least two of the following: cough, sputum") == (2, None)
    assert k_of_n("with 2 of the 4 clinical signs") == (2, 4)
    assert k_of_n("at least one of the following") is None  # plain "any", as v1
    assert k_of_n("Stage 3 of AKI") is None and k_of_n("at least 2 organ dysfunction") is None
    assert split_ratio("PaO2 / FiO2") == ("PaO2", "FiO2")
    assert split_ratio("PaO2 to FiO2 ratio") == ("PaO2", "FiO2")
    assert split_ratio("heart rate") is None


def test_a1_ratio_from_two_measurements():
    spec = SPEC.model_copy(update={"ratios": {"I1:PaO2 / FiO2": RatioDef(
        numerator=[PAO2], denominator=[FIO2], denominator_percent=True)}})
    cc, df = _run([PF], spec)
    c = cc.criteria[0]
    assert c.status == "compiled", c.reasons
    assert _met(df, "c_i1") == [1]  # p2's 40% is 0.4 -> 200; p3 too far apart; p4 wrong order
    assert "ratio of Measurement {400}" in c.description[0]
    # v1 ignores the ratio sets: not compiled, as before
    cc1 = compile_protocol(TargetTrialProtocol(protocol_id="T", eligibility=[PF]),
                           spec.model_copy(update={"version": "v1"}))
    assert cc1.criteria[0].status == "not_compiled"
    # without the percentage rule p2's FiO2 of 40 gives 2: met (the rule matters)
    spec2 = SPEC.model_copy(update={"ratios": {"I1:PaO2 / FiO2": RatioDef(
        numerator=[PAO2], denominator=[FIO2])}})
    _, df = _run([PF], spec2)
    assert _met(df, "c_i1") == [1, 2]


def _signs(text, logic="any"):
    return Criterion(id="I2", kind="inclusion", text=text, atom_logic=logic, atoms=[
        CriterionAtom(concepts=[_ref("heart rate", cid=HR)], value=_v(">", 90)),
        CriterionAtom(concepts=[_ref("systolic blood pressure", cid=SBP)], value=_v("<", 90)),
        CriterionAtom(concepts=[_ref("lactate", cid=LAC)], value=_v(">", 2))])


def test_a2_at_least_k_of_n_atoms():
    cc, df = _run([_signs("at least 2 of the following 3: HR > 90, SBP < 90, lactate > 2")], SPEC)
    assert cc.criteria[0].status == "compiled"
    assert _met(df, "c_i2") == [1, 5]  # p2 has one sign only
    assert any("at least 2 of 3" in w for w in cc.criteria[0].warnings)
    _, df1 = _run([_signs("at least 2 of the following 3")],
                  SPEC.model_copy(update={"version": "v1"}))
    assert _met(df1, "c_i2") == [1, 2, 5]  # v1: any one
    # the text names 4 items but the draft lists 3: compiled as drafted, with a warning
    cc, df = _run([_signs("2 of the 4 signs")], SPEC)
    assert _met(df, "c_i2") == [1, 2, 5]
    assert any("compiled as drafted" in w for w in cc.criteria[0].warnings)


def test_a2_at_least_k_concepts_of_one_atom():
    crit = Criterion(id="I3", kind="inclusion", text="at least two of the following findings",
                     atoms=[CriterionAtom(concept_logic="any", concepts=[
                         _ref("heart rate", cid=HR), _ref("systolic blood pressure", cid=SBP),
                         _ref("lactate", cid=LAC)])])  # fmt: skip
    cc, df = _run([crit], SPEC)
    assert cc.criteria[0].status == "compiled"
    assert _met(df, "c_i3") == [1, 2, 5]  # any record: p1, p2 have 2, p5 has 3
    crit3 = crit.model_copy(update={"text": "at least three of the following findings"})
    _, df = _run([crit3], SPEC)
    assert _met(df, "c_i3") == [5]


def test_a3_composite_outcome_through_the_spec():
    p = TargetTrialProtocol(
        protocol_id="T", eligibility=[],
        treatment_strategies=[
            TreatmentStrategy(label="A", description="a", components=[
                TreatmentComponent(concept=_ref("drug a", "Drug", 700))]),
            TreatmentStrategy(label="P", description="placebo", is_comparator=True)],
        outcomes=[Outcome(name="death or kidney failure", primary=True,
                          horizon=Duration(amount=28, unit="day"))])  # fmt: skip
    spec = SPEC.model_copy(update={"outcome": OutcomeSpec(
        events=[EventDef(domain="Condition", concept_ids=[600])], death=True,
        note="data-v3 A3: components 'death', 'kidney failure'")})
    cc = compile_protocol(p, spec)
    assert cc.frame_sql is not None
    f = _db().execute(cc.frame_sql).df().set_index("person_id")
    assert f.loc[3, "event"] == 1 and abs(f.loc[3, "time"] - 2) < 1e-6  # kidney failure day 2
    assert f.loc[1, "event"] == 1 and abs(f.loc[1, "time"] - 5) < 1e-6  # death day 5
    assert f.loc[2, "event"] == 0


def test_a2_unseen_items_lower_the_count():
    """An item that cannot be seen may be met: at least k - (unseen) of the found items."""
    from agentic_tte.protocol import MappingStatus

    gone = ConceptRef(name="purulent sputum", domain="Measurement",
                      status=MappingStatus.UNMAPPABLE)  # fmt: skip
    crit = Criterion(id="I3", kind="inclusion", text="at least two of the following 4 findings",
                     atoms=[CriterionAtom(concept_logic="any", concepts=[
                         _ref("heart rate", cid=HR), _ref("systolic blood pressure", cid=SBP),
                         _ref("lactate", cid=LAC), gone])])  # fmt: skip
    cc, df = _run([crit], SPEC)
    assert _met(df, "c_i3") == [1, 2, 5]  # 1 of the 3 found, as in v1
    w = cc.criteria[0].warnings
    assert any("at least 1 of the 3 found (not 2)" in x for x in w)
    crit3 = crit.model_copy(update={"text": "at least three of the following 4 findings"})
    _, df = _run([crit3], SPEC)
    assert _met(df, "c_i3") == [1, 2, 5]  # 2 of 3: p1, p2 have two records, p5 three


def test_an_exclusion_that_is_the_time_zero_event_is_not_applied():
    """Time zero is a Visit 10 record: excluding "admitted (Visit 10) for <a qualifier the draft
    dropped> or condition 600" would remove everyone, so v2 does not apply it."""
    from agentic_tte.protocol import TemporalConstraint, TemporalRelation

    visit = _ref("admission to ICU", "Visit", 10)
    e10 = Criterion(id="E10", kind="exclusion", text="admitted for burns or kidney failure",
                    atom_logic="any", atoms=[CriterionAtom(concepts=[visit]),
                                             CriterionAtom(concepts=[_ref("kidney failure",
                                                                         "Condition", 600)])])
    cc, df = _run([e10], SPEC)
    assert cc.criteria[0].status == "not_compiled"
    assert "is the time-zero event" in cc.criteria[0].reasons[0]
    assert df["eligible"].all()  # not applied: no one is removed
    cc1, df1 = _run([e10], SPEC.model_copy(update={"version": "v1"}))
    assert cc1.criteria[0].status == "compiled" and not df1["eligible"].any()  # v1 unchanged
    # an earlier admission (strictly before time zero) is a real exclusion
    before = CriterionAtom(concepts=[visit], temporal=TemporalConstraint(
        relation=TemporalRelation.X_BEFORE_Y, window=Duration(amount=30, unit="day")))
    prior = Criterion(id="E1", kind="exclusion", text="ICU admission in the last 30 days",
                      atoms=[before])
    assert _run([prior], SPEC)[0].criteria[0].status == "compiled"
    # as an inclusion it is harmless and compiled
    inc = Criterion(id="I1", kind="inclusion", text="admitted to the ICU",
                    atoms=[CriterionAtom(concepts=[visit])])
    assert _run([inc], SPEC)[0].criteria[0].status == "compiled"


def test_a_range_with_one_bound_missing_is_not_compiled():
    """SCORING item 41, F2: a 'between' value without one bound is reported, never guessed."""
    for version in ("v1", "v2"):
        spec = SPEC.model_copy(update={"version": version})
        for v in (ValueConstraint(comparator="between", value=100),
                  ValueConstraint(comparator="between", upper=140)):
            c = Criterion(id="I2", kind="inclusion", text="heart rate in a range",
                          atoms=[CriterionAtom(concepts=[_ref("heart rate", cid=HR)], value=v)])
            cc, df = _run([c], spec)
            assert cc.criteria[0].status == "not_compiled"
            assert "a range with one bound missing" in cc.criteria[0].reasons[0]
            assert df["eligible"].all()  # not applied
        ok = Criterion(id="I2", kind="inclusion", text="heart rate 100 to 140",
                       atoms=[CriterionAtom(concepts=[_ref("heart rate", cid=HR)], value=(
                           ValueConstraint(comparator="between", value=100, upper=140)))])
        cc, df = _run([ok], spec)
        assert cc.criteria[0].status == "compiled" and _met(df, "c_i2") == [1, 2, 5]
        up = Criterion(id="I2", kind="inclusion", text="heart rate at most 125",
                       atoms=[CriterionAtom(concepts=[_ref("heart rate", cid=HR)], value=(
                           ValueConstraint(comparator="<=", upper=125)))])
        cc, df = _run([up], spec)  # the bound the SQL uses is the one the text shows
        assert cc.criteria[0].status == "compiled"
        assert any("<= 125" in d for d in cc.criteria[0].description)
