"""SCORING item 40, E-A: the labels template and its completeness check."""

import importlib.util
import sys
from pathlib import Path

_spec = importlib.util.spec_from_file_location(
    "emulability", Path(__file__).parents[1] / "eval/emulability.py")
em = importlib.util.module_from_spec(_spec)
sys.modules["emulability"] = em
_spec.loader.exec_module(em)


def test_template_holds_the_22_trials_and_no_pipeline_output():
    d = em.template()
    assert len(d["trials"]) == 22
    assert sum(t["set"] == "core" for t in d["trials"]) == 12
    assert {t["nct_id"] for t in d["trials"] if t["set"] == "breadth"} == set(em.BREADTH)
    keys = {k for t in d["trials"] for k in t}
    assert keys == {"nct_id", "acronym", "title", "set", "registry", "components", "notes"}
    assert len(em.problems(d)) == 1 + 22 * 4 * 2


def test_check_and_trial_label():
    d = em.template()
    d["rater"] = {"name": "A", "role": "ICU physician", "date": "2026-12-14"}
    for t in d["trials"]:
        for c in t["components"].values():
            c.update(label="emulable", reason="recorded")
    assert em.problems(d) == []
    t = d["trials"][0]
    assert em.trial_label(t) == "emulable"
    t["components"]["primary_outcome"]["label"] = "not_emulable"
    assert em.trial_label(t) == "not_emulable"
    t["components"]["treatment"]["label"] = "maybe"
    assert any("treatment: label" in p for p in em.problems(d))
    d["trials"].pop()
    assert any("trial missing" in p for p in em.problems(d))


def test_workbook_round_trip(tmp_path):
    sys.path.insert(0, str(Path(__file__).parents[1] / "eval"))
    import emulability_xlsx as ex
    from openpyxl import load_workbook

    path = ex.build(tmp_path / "rating.xlsx")
    wb = load_workbook(path)
    assert wb.sheetnames == ["Instructions", "Rater", "Labels"]
    ws = wb["Labels"]
    assert ws["B3"].value == "NCT00148278" and ws["B24"].value and ws["B25"].value is None
    assert ws["E3"].hyperlink.target == "https://clinicaltrials.gov/study/NCT00148278"
    assert ws.data_validations.dataValidation[0].formula1 == '"emulable,not emulable"'
    assert ws["O3"].value.startswith('=IF(COUNTA(F3,H3,J3,L3)<4,"incomplete"')
    assert "set" not in {c.value for c in ws[1]} and "Set" not in {c.value for c in ws[1]}
    # a clinician fills it in
    r = wb["Rater"]
    r["B2"], r["B3"], r["B4"] = "Dr A", "Intensivist", "2026-12-20"
    for row in range(3, 25):
        for c in "FHJL":
            ws[f"{c}{row}"] = "emulable"
        for c in "GIKM":
            ws[f"{c}{row}"] = "recorded"
    ws["J3"] = "Not emulable"
    ws["K3"] = "not recorded"
    wb.save(path)
    d = ex.read(path)
    assert em.problems(d) == []
    t = next(t for t in d["trials"] if t["nct_id"] == "NCT00148278")
    assert t["components"]["primary_outcome"] == {"label": "not_emulable",
                                                  "reason": "not recorded"}
    assert em.trial_label(t) == "not_emulable" and t["set"] == "breadth"
    ws["F4"] = "maybe"
    wb.save(path)
    assert any("treatment: label" in p for p in em.problems(ex.read(path)))
