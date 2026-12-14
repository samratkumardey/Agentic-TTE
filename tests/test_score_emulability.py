"""SCORING item 40, E-B to E-D, on made-up runs and labels."""

import importlib.util
import json
from pathlib import Path

spec = importlib.util.spec_from_file_location(
    "score_emulability", Path(__file__).resolve().parents[1] / "eval" / "score_emulability.py")
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)

COMP = ("treatment", "comparator", "primary_outcome", "population_time_zero")


def _trial(nct, bad=()):
    return {"nct_id": nct, "acronym": nct, "title": nct, "set": "breadth",
            "components": {c: {"label": "not_emulable" if c in bad else "emulable",
                               "reason": "r"} for c in COMP}}


def _run(root, nct, status, analysis=None, stop=None, report=""):
    d = root / nct
    d.mkdir(parents=True)
    if status is None:  # a crash: no result.json
        return
    (d / "result.json").write_text(json.dumps(
        {"nct_id": nct, "status": status, "stop_reason": stop, "analysis": analysis}))
    (d / "report.md").write_text(report, encoding="utf-8")


def test_decisions_categories_and_e_d(tmp_path, monkeypatch):
    labels = tmp_path / "emulability.json"
    labels.write_text(json.dumps({"trials": [
        _trial("A"), _trial("B"), _trial("C", bad=("primary_outcome",)),
        _trial("D", bad=("treatment",)), _trial("E"), _trial("F"), _trial("G")]}))
    monkeypatch.setattr(mod, "LABELS", labels)
    run = tmp_path / "mimic-breadth-v9"
    gate_ok = "## Data Support Gate: AMBER\n"
    _run(run, "A", "auto_approved", {"x": 1}, report=gate_ok)                  # correct pass
    _run(run, "B", "stopped", stop="the design failed the audit 3 times")      # wrong refusal
    _run(run, "C", "blocked", report="## Data Support Gate: RED (run blocked)\n"
         "- 🔴 Outcome: no records for the outcome concept\n")                  # correct refusal
    _run(run, "D", "auto_approved", {"x": 1}, report=gate_ok)                  # wrong pass
    _run(run, "E", None)                                                       # crash
    _run(run, "F", "excluded_s8")
    _run(run, "G", "auto_approved", None,
         report=gate_ok + "analysis skipped: no analysis frame (criterion I2 not compiled)\n")
    e5 = {"Breadth set (secondary, exploratory)": {"trials": [
        {"nct_id": "A", "theta_e": 1.0, "standardized": True, "estimate": False,
         "regulatory": True, "direction": True},
        {"nct_id": "B", "theta_e": None}, {"nct_id": "E", "theta_e": None},
        {"nct_id": "G", "theta_e": None}]}}
    s = mod.score(run, "breadth", e5)
    by = {r["nct_id"]: r for r in s["trials"]}
    assert s["decision"]["counts"] == {"correct pass": 1, "correct refusal": 1,
                                       "wrong refusal": 3, "wrong pass": 1}
    assert s["decision"]["sensitivity"] == (1, 4) and s["decision"]["specificity"] == (1, 2)
    assert by["F"]["excluded_s8"] and by["F"]["pass"] is None
    assert by["B"]["category"] == "design"
    assert by["C"]["category"] == "data limitation"
    assert by["E"]["category"] == "software"
    assert by["G"]["category"] == "expressibility"
    assert s["stated_reason"] == (4, 4)
    assert s["gate"]["counts"]["correct refusal"] == 1 and by["B"]["gate"] is None
    assert s["e_d"]["standardized"] == {"all_emulable": (1, 4), "analysed_emulable": (1, 1)}
    md = mod.to_markdown(s)
    assert "wrong pass" in md and "E-D" in md
    assert mod.main([str(run), "--set", "pooled"]) == 2
