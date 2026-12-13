"""SOFA from OMOP (SCORING item 39, B2) on a made-up database scored by hand, and E2 (b)'s
comparison with made-up mimic-code first_day_sofa exports."""

import importlib.util
import sys
from pathlib import Path

import pandas as pd
import pytest

from agentic_tte.omop.compiler import CompileSpec, EventDef, compile_protocol
from agentic_tte.omop.severity import resolve
from agentic_tte.synth import omop as so
from tests.test_severity import _protocol

EVAL = Path(__file__).parents[1] / "eval"
_spec = importlib.util.spec_from_file_location("e2b_sofa", EVAL / "e2b_sofa.py")
e2b = importlib.util.module_from_spec(_spec)
sys.modules["e2b_sofa"] = e2b
_spec.loader.exec_module(e2b)

INTIME = pd.Timestamp("2150-01-01 08:00")
H = pd.Timedelta(hours=1)
CODES = {  # concept_id: (name, vocabulary, code)
    1: ("Oxygen [Partial pressure] in Arterial blood", "LOINC", "2703-7"),
    2: ("Inhaled oxygen concentration", "LOINC", "3150-0"),
    3: ("Platelets [#/volume] in Blood by Automated count", "LOINC", "777-3"),
    4: ("Bilirubin.total [Mass/volume] in Serum or Plasma", "LOINC", "1975-2"),
    5: ("Mean blood pressure", "LOINC", "8478-0"),
    6: ("Glasgow coma score total", "LOINC", "9269-2"),
    7: ("Glasgow coma score eye opening", "LOINC", "9267-6"),
    8: ("Glasgow coma score verbal", "LOINC", "9270-0"),
    9: ("Glasgow coma score motor", "LOINC", "9268-4"),
    10: ("Creatinine [Mass/volume] in Serum or Plasma", "LOINC", "2160-0"),
    11: ("Lactate [Moles/volume] in Blood", "LOINC", "32693-4"),
    12: ("Lactate [Moles/volume] in Serum or Plasma", "LOINC", "2524-7"),
    13: ("Adrenergic and dopaminergic agents", "ATC", "C01CA"),
    14: ("vasopressin (argipressin)", "ATC", "H01BA01"),
    15: ("Oxygen [Partial pressure] in Blood", "LOINC", "11556-8"),
    16: ("Mean blood pressure by Noninvasive", "LOINC", "76536-2"),
    17: ("Specimen type", "LOINC", "spec"),
    37158404: ("Invasive mechanical ventilation", "SNOMED", "v"),
    1321341: ("norepinephrine", "RxNorm", "n"),
}


def _db():
    concept = pd.DataFrame([{"concept_id": i, "concept_name": n, "vocabulary_id": v,
                             "concept_code": c} for i, (n, v, c) in CODES.items()])
    t = INTIME + 12 * H  # every record on day 1
    m = [  # person 1: P/F 160 on a ventilator, platelets 40, bilirubin 2.5, GCS 2+1+3, creat 4
        (1, 1, t, 80.0), (1, 2, t - H, 50.0), (1, 3, t, 40.0), (1, 4, t, 2.5),
        (1, 7, t, 2.0), (1, 8, t, 1.0), (1, 9, t, 3.0), (1, 10, t, 4.0),
        # person 2: P/F 80 / 0.21 = 381, MAP 65, GCS 15, creatinine 1.0
        (2, 1, t, 80.0), (2, 2, t - 2 * H, 21.0), (2, 3, t, 200.0), (2, 4, t, 0.5),
        (2, 5, t, 65.0), (2, 6, t, 15.0), (2, 10, t, 1.0),
        # person 3: a platelet count 7 h before ICU admission, outside the window
        (3, 3, INTIME - 7 * H, 10.0),
        # person 4: a blood-code pO2 60 from an arterial sample, FiO2 0.5 -> P/F 120, not
        # ventilated -> respiration 2; person 5: the same from a venous sample (not read) and a
        # cuff mean pressure of 60 -> cardiovascular 1
        (4, 15, t, 60.0), (4, 17, t, "ART."), (4, 2, t - H, 50.0),
        (5, 15, t, 30.0), (5, 17, t, "VEN."), (5, 2, t - H, 50.0), (5, 16, t, 60.0),
        # person 6: eye 1, verbal 1 charted "No Response-ETT", motor 4: intubated, so the scale
        # is taken as 15 (cns 0) rather than 6 (cns 3)
        (6, 7, t, 1.0), (6, 8, t, (1.0, "No Response-ETT")), (6, 9, t, 4.0),
    ]
    meas = pd.DataFrame([{"person_id": p, "measurement_concept_id": c, "measurement_datetime": x,
                          "measurement_date": x.date(),
                          "value_as_number": v[0] if isinstance(v, tuple)
                          else None if isinstance(v, str) else v,
                          "value_source_value": v[1] if isinstance(v, tuple)
                          else v if isinstance(v, str) else None}
                         for p, c, x, v in m])  # fmt: skip
    detail = pd.DataFrame([{"person_id": i, "visit_detail_concept_id": 32037,
                            "visit_detail_start_datetime": INTIME,
                            "visit_detail_start_date": INTIME.date()} for i in (1, 2, 3, 4, 5, 6)])
    drug = pd.DataFrame([{"person_id": 1, "drug_concept_id": 1321341,
                          "drug_exposure_start_datetime": t, "drug_exposure_start_date": t.date(),
                          "drug_exposure_end_datetime": t + 5 * H}])
    proc = pd.DataFrame([{"person_id": 1, "procedure_concept_id": 37158404,
                          "procedure_datetime": INTIME + H, "procedure_date": INTIME.date()}])
    anc = pd.DataFrame({"ancestor_concept_id": [13], "descendant_concept_id": [1321341]})
    return so.write_duckdb({"concept": concept, "measurement": meas, "visit_detail": detail,
                            "drug_exposure": drug, "procedure_occurrence": proc,
                            "concept_ancestor": anc})  # fmt: skip


def test_sofa_scored_by_hand():
    s = e2b.omop_sofa(_db()).set_index("person_id")
    assert s.loc[1, ["respiration", "coagulation", "liver", "cardiovascular", "cns",
                     "renal"]].tolist() == [3, 3, 2, 3, 3, 3]  # fmt: skip
    assert s.loc[1, "sofa"] == 17
    assert s.loc[2, ["respiration", "cardiovascular", "sofa"]].tolist() == [1, 1, 2]
    assert s.loc[3, "sofa"] == 0  # the platelet count is outside the window; nothing else
    assert s.loc[4, ["respiration", "sofa"]].tolist() == [2, 2]  # arterial sample, capped at 2
    assert s.loc[5, ["respiration", "cardiovascular", "sofa"]].tolist() == [0, 1, 1]
    assert s.loc[6, ["cns", "sofa"]].tolist() == [0, 0]  # intubated: GCS taken as 15


def test_resolve_needs_sofa_concepts():
    con = so.write_duckdb({"concept": pd.DataFrame([
        {"concept_id": i, "concept_name": n, "vocabulary_id": v, "concept_code": c}
        for i, (n, v, c) in CODES.items() if c != "1975-2"])})  # fmt: skip
    with pytest.raises(ValueError, match="sofa_bilirubin"):
        resolve(con)
    assert "sofa_bilirubin" not in resolve(con, sofa=False).items


def test_comparison_with_mimic_code(tmp_path):
    icu = pd.DataFrame({"subject_id": [1, 2, 3], "stay_id": [11, 12, 13],
                        "icu_intime": [INTIME] * 3, "admission_age": [70, 60, 50],
                        "first_icu_stay": [True] * 3})
    icu.to_csv(tmp_path / "icustay_detail.csv.gz", index=False)
    # mimic-code: person 1 cardiovascular 4 (a high dose), renal 4 (urine output); 2 and 3 agree
    pd.DataFrame({"stay_id": [11, 12, 13], "sofa": [19, 2, 0], "respiration": [3, 1, 0],
                  "coagulation": [3, 0, 0], "liver": [2, 0, 0], "cardiovascular": [4, 1, 0],
                  "cns": [3, 0, 0], "renal": [4, 0, 0]}).to_csv(
        tmp_path / "first_day_sofa.csv.gz", index=False)
    rows = {r["part"]: r for r in e2b.compare(e2b.omop_sofa(_db()),
                                              e2b.reference_sofa(tmp_path))}
    assert rows["respiration"]["exact"] == 1.0 and rows["respiration"]["compared"] == 3
    assert rows["cardiovascular"]["ours_lower"] == 1
    assert rows["sofa"]["mean_difference"] == pytest.approx(-2 / 3)
    assert rows["sofa"]["within_2"] == 1.0
    md = e2b.to_markdown(list(rows.values()))
    assert "E2 (b)" in md and "Pearson r" in md


def test_frame_has_sofa():
    from tests.test_severity import _db as frame_db

    con = frame_db()
    con.execute("ALTER TABLE measurement ADD COLUMN IF NOT EXISTS value_source_value VARCHAR")
    con.execute("INSERT INTO concept SELECT * FROM (VALUES " + ", ".join(
        f"({i}, '{n}', '{v}', '{c}')" for i, (n, v, c) in CODES.items()
        if v == "LOINC" and c not in ("32693-4", "2524-7", "2160-0")) + ")")  # fmt: skip
    spec = CompileSpec(time_zero=EventDef(domain="Visit", concept_ids=[10]), version="v2",
                       severity=resolve(con))  # fmt: skip
    cc = compile_protocol(_protocol(), spec)
    assert "sofa" in cc.frame_columns
    f = con.execute(cc.frame_sql).df().set_index("person_id")
    # person 1: vasopressor running (cardiovascular 3) and creatinine none -> 3; person 2:
    # creatinine 1.1 (renal 0) and nothing else -> 0
    assert f.loc[1, "sofa"] == 3 and f.loc[2, "sofa"] == 0


def test_concept_diagnostic():
    con = _db()
    con.execute("ALTER TABLE measurement ADD COLUMN measurement_source_value VARCHAR")
    con.execute("UPDATE measurement SET measurement_source_value = '50821' "
                "WHERE measurement_concept_id = 1")
    con.execute("CREATE TABLE observation (person_id BIGINT, observation_concept_id BIGINT, "
                "observation_source_value VARCHAR)")
    con.execute("INSERT INTO observation VALUES (1, 0, '220052')")
    md = e2b.diagnose(con)
    assert "| sofa_pao2 | LOINC 2703-7 Oxygen [Partial pressure] in Arterial blood | <11 | <11 |" \
        in md  # fmt: skip
    assert "| 50821 pO2 (blood gas, lab) | measurement | 1 | Oxygen [Partial pressure]" in md
    assert "| 220052 Arterial BP mean (chart) | observation | 0 | – |" in md
    assert "| 2 | Inhaled oxygen concentration | LOINC | 3150-0 |" in md
    assert "### Blood gas specimen types (item 52033)" in md
    assert "### GCS verbal values (item 223900)" in md
