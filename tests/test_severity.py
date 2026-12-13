"""B2 (SCORING item 39): the standard severity covariates resolved from the vocabulary, read at
time zero by compiler-v2, read through the grace period for B1, and S-MI as v2's primary."""

import numpy as np
import pandas as pd
import pytest

from agentic_tte.agents.statistician import analyze, analyze_mi
from agentic_tte.omop.compiler import CompileSpec, EventDef, compile_protocol
from agentic_tte.omop.severity import resolve
from agentic_tte.protocol import (
    ConceptRef,
    Duration,
    Outcome,
    TargetTrialProtocol,
    TreatmentComponent,
    TreatmentStrategy,
)
from agentic_tte.synth import omop as so
from agentic_tte.synth.dgp import Scenario, generate

T0 = pd.Timestamp("2020-01-10 12:00")
H = pd.Timedelta(hours=1)
NOREPI, ATC_C01CA, ATC_H01BA01, LACT, LACT2, CREAT, VENT, DRUG = (
    1321341, 21600001, 21600002, 3047181, 3047182, 3016723, 37158404, 700)


def _vocab(**overrides):
    rows = [(ATC_C01CA, "Adrenergic and dopaminergic agents", "ATC", "C01CA"),
            (ATC_H01BA01, "vasopressin (argipressin)", "ATC", "H01BA01"),
            (LACT, "Lactate [Moles/volume] in Blood", "LOINC", "32693-4"),
            (LACT2, "Lactate [Moles/volume] in Serum or Plasma", "LOINC", "2524-7"),
            (CREAT, "Creatinine [Mass/volume] in Serum or Plasma", "LOINC", "2160-0"),
            (VENT, "Invasive mechanical ventilation", "SNOMED", "x"),
            (NOREPI, "norepinephrine", "RxNorm", "y")]
    df = pd.DataFrame(rows, columns=["concept_id", "concept_name", "vocabulary_id",
                                     "concept_code"])  # fmt: skip
    for cid, name in overrides.items():
        df.loc[df.concept_id == int(cid), "concept_name"] = name
    return df


def _db():
    ids = [1, 2, 3]
    b = T0 - pd.Timedelta(days=365.25 * 60)
    person = pd.DataFrame([{"person_id": i, "gender_concept_id": 8532 if i == 2 else 8507,
                            "year_of_birth": b.year, "month_of_birth": b.month,
                            "day_of_birth": b.day, "birth_datetime": b} for i in ids])
    op = pd.DataFrame({"person_id": ids,
                       "observation_period_start_date": pd.Timestamp("2019-01-01").date(),
                       "observation_period_end_date": pd.Timestamp("2020-12-31").date()})
    visit = pd.DataFrame([
        {"person_id": 1, "visit_concept_id": 9201, "visit_start_datetime": T0 - 5 * H,
         "visit_start_date": T0.date(), "visit_source_value": "EW EMER."},
        {"person_id": 2, "visit_concept_id": 9201, "visit_start_datetime": T0 - 5 * H,
         "visit_start_date": T0.date(), "visit_source_value": "ELECTIVE"},
        {"person_id": 3, "visit_concept_id": 9201, "visit_start_datetime": T0 - 5 * H,
         "visit_start_date": T0.date(), "visit_source_value": None}]
        + [{"person_id": i, "visit_concept_id": 10, "visit_start_datetime": T0,
            "visit_start_date": T0.date(), "visit_source_value": None} for i in ids])
    detail = pd.DataFrame([{"person_id": 99, "visit_detail_concept_id": 0,
                            "visit_detail_start_datetime": T0,
                            "visit_detail_start_date": T0.date()}])
    drug = pd.DataFrame([
        # p1: norepinephrine started 30 h before, still running 2 h before time zero
        {"person_id": 1, "drug_concept_id": NOREPI, "drug_exposure_start_datetime": T0 - 30 * H,
         "drug_exposure_start_date": T0.date(), "drug_exposure_end_datetime": T0 - 2 * H},
        # p2: stopped 26 h before: not running in the 24 h window
        {"person_id": 2, "drug_concept_id": NOREPI, "drug_exposure_start_datetime": T0 - 40 * H,
         "drug_exposure_start_date": T0.date(), "drug_exposure_end_datetime": T0 - 26 * H},
        # p3: started on grace day 1 (for B1)
        {"person_id": 3, "drug_concept_id": NOREPI, "drug_exposure_start_datetime": T0 + 20 * H,
         "drug_exposure_start_date": T0.date(), "drug_exposure_end_datetime": T0 + 30 * H},
        {"person_id": 1, "drug_concept_id": DRUG, "drug_exposure_start_datetime": T0 + 10 * H,
         "drug_exposure_start_date": T0.date(), "drug_exposure_end_datetime": T0 + 10 * H}])
    meas = pd.DataFrame([{"person_id": p, "measurement_concept_id": c, "measurement_datetime": t,
                          "measurement_date": t.date(), "value_as_number": v}
                         for p, c, t, v in [(1, LACT, T0 - 3 * H, 4.0), (1, LACT2, T0 - H, 3.0),
                                            (2, CREAT, T0 - 2 * H, 1.1),
                                            (2, LACT, T0 + 30 * H, 6.0)]])  # fmt: skip
    proc = pd.DataFrame([{"person_id": 2, "procedure_concept_id": VENT,
                          "procedure_datetime": T0 - 4 * H, "procedure_date": T0.date()}])
    anc = pd.DataFrame({"ancestor_concept_id": [ATC_C01CA], "descendant_concept_id": [NOREPI]})
    death = pd.DataFrame({"person_id": pd.Series(dtype="int64"),
                          "death_date": pd.Series(dtype="object"),
                          "death_datetime": pd.Series(dtype="datetime64[ns]")})
    return so.write_duckdb({"concept": _vocab(), "person": person, "observation_period": op,
                            "visit_occurrence": visit, "visit_detail": detail,
                            "drug_exposure": drug, "measurement": meas,
                            "procedure_occurrence": proc, "concept_ancestor": anc,
                            "death": death, "condition_occurrence": pd.DataFrame({
                                "person_id": [9], "condition_concept_id": [0],
                                "condition_start_datetime": [T0],
                                "condition_start_date": [T0.date()]})})  # fmt: skip


def test_resolve_from_codes_and_checks_names():
    sev = resolve(_db(), sofa=False)
    assert sev.items["vasopressor"].concept_ids == [ATC_C01CA, ATC_H01BA01]
    assert sev.items["vasopressor"].descendants
    assert sev.items["lactate"].concept_ids == [LACT, LACT2]
    assert sev.items["ventilation"].concept_ids == [VENT]
    bad = so.write_duckdb({"concept": _vocab(**{str(VENT): "Oxygen therapy"})})
    with pytest.raises(ValueError, match="ventilation"):
        resolve(bad, sofa=False)
    gone = so.write_duckdb({"concept": _vocab().query("concept_code != '2160-0'")})
    with pytest.raises(ValueError, match="2160-0"):
        resolve(gone, sofa=False)


def _protocol():
    return TargetTrialProtocol(
        protocol_id="T", treatment_strategies=[
            TreatmentStrategy(label="A", description="a", grace_period=Duration(amount=2,
                                                                                unit="day"),
                              components=[TreatmentComponent(concept=ConceptRef(
                                  name="drug a", domain="Drug", omop_concept_id=DRUG))]),
            TreatmentStrategy(label="P", description="placebo", is_comparator=True)],
        outcomes=[Outcome(name="28-day mortality", primary=True,
                          horizon=Duration(amount=28, unit="day"))])  # fmt: skip


def test_frame_has_the_severity_columns_and_tv_rows():
    con = _db()
    spec = CompileSpec(time_zero=EventDef(domain="Visit", concept_ids=[10]), version="v2",
                       severity=resolve(con, sofa=False))  # fmt: skip
    cc = compile_protocol(_protocol(), spec)
    f = con.execute(cc.frame_sql).df().set_index("person_id")
    for col in ("age", "female", "emergency_admission", "vasopressor", "ventilation", "lactate",
                "creatinine"):
        assert col in cc.frame_columns
    assert f.loc[1, "emergency_admission"] == 1 and f.loc[2, "emergency_admission"] == 0
    assert pd.isna(f.loc[3, "emergency_admission"])  # no admission type recorded
    assert f.vasopressor.to_dict() == {1: 1, 2: 0, 3: 0}  # running, stopped, not yet
    assert f.ventilation.to_dict() == {1: 0, 2: 1, 3: 0}
    assert f.loc[1, "lactate"] == 3.0 and pd.isna(f.loc[2, "lactate"])  # the latest value
    assert f.loc[2, "creatinine"] == 1.1 and f.loc[2, "female"] == 1
    tv = con.execute(cc.tv_sql).df()
    assert cc.tv_columns == ["person_id", "time", "vasopressor", "ventilation", "lactate",
                             "creatinine"]  # fmt: skip
    got = {(r.person_id, round(r.time, 3)) for r in tv.itertuples()}
    assert got == {(3, round(20 / 24, 3)), (2, 1.25)}  # p3's vasopressor, p2's lactate day 1.25
    # v1 ignores the severity set
    cc1 = compile_protocol(_protocol(), spec.model_copy(update={"version": "v1"}))
    assert "lactate" not in cc1.frame_columns and cc1.tv_sql is None


P = TargetTrialProtocol(protocol_id="S", treatment_strategies=[
    TreatmentStrategy(label="T", description="t"),
    TreatmentStrategy(label="C", description="c", is_comparator=True)])  # fmt: skip


def test_s_mi_is_the_v2_primary_when_values_are_missing():
    c = generate(Scenario(n=1500, seed=8, missing_lactate=0.3))
    f = c.frame
    mi = {"m": 3, "iterations": 3, "n_bootstrap": 10}
    r = analyze_mi(f, P, confounders=c.confounders, horizon_days=28.0, n_bootstrap=10, mi=mi)
    assert r.primary_method.endswith("(S-MI)") and len(r.estimates) == 1
    assert r.dropped_missing == 0 and r.n_analysed <= len(f)
    assert any("S-MI is the primary" in n for n in r.notes)
    assert r.risk_measures and r.risk_measures["method"].endswith("(S-MI)")
    truth = c.truth["marginal_hr"]
    cc = analyze(f, P, confounders=c.confounders, horizon_days=28.0, version="v2")
    assert np.isfinite(r.primary.hr) and r.primary.lower < r.primary.upper
    assert abs(np.log(r.primary.hr / truth)) < 0.35 and cc.dropped_missing > 0
    # nothing missing: the plain v2 analysis
    c2 = generate(Scenario(n=800, seed=9))
    r2 = analyze_mi(c2.frame, P, confounders=c2.confounders, horizon_days=28.0)
    assert not r2.primary_method.endswith("(S-MI)") and r2.version == "v2"
    # a confounder missing for everyone is left out with a note
    f3 = c2.frame.assign(empty=np.nan)
    r3 = analyze_mi(f3, P, confounders=[*c2.confounders, "empty"], horizon_days=28.0)
    assert "empty" not in r3.confounders and any("'empty'" in n for n in r3.notes)
