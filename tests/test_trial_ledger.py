"""The per-trial ledger, on made-up runs: stages, criteria, audit, gate, reviews and blinding."""

import importlib.util
import json
import sys
from pathlib import Path

EVAL = Path(__file__).resolve().parents[1] / "eval"
sys.path.insert(0, str(EVAL))
spec = importlib.util.spec_from_file_location("trial_ledger", EVAL / "trial_ledger.py")
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)

COMP = ("treatment", "comparator", "primary_outcome", "population_time_zero")

REPORT = """# Replay: A

Status: **auto_approved**.

## Reviews

| Stage | Reviewer | Automatic | Decision | Note | Time |
|---|---|---|---|---|---|
| design | AutoApprove | yes | approve | – | t |
| concepts | rulebook-v1 | rule | approve | – | t |
| gate | SKD | no | proceed | – | t |

## Supervisor

Fixed routing policy. Used: 14 steps, 3 LLM requests (900 tokens).

## Protocol audit: A

**Passed**

| Check | Result |
|---|---|

## Data Support Gate: AMBER

| Check | Status | Detail |
|---|---|---|
| Vocabulary | 🟢 green | ok |
| Protocol concepts | 🟠 amber | 2 unmapped |
| Feasibility | 🟠 amber | wider cohort |

## Compiled cohort: A (protocol v1)

| Criterion | Status | Compiled as | Reasons and warnings |
|---|---|---|---|
| I1 (inclusion): Age ≥ 18 | compiled | age >= 18 | – |
| I2 (inclusion): Septic shock | not_compiled | – | **unmappable** |
| E1 (exclusion): Consent refused | not_emulable | – | **administrative** |

## Effect estimates

SECRET 0.42 (0.1 to 0.9)
"""


def _trial(nct, bad=()):
    return {"nct_id": nct, "acronym": nct, "title": nct, "set": "breadth",
            "components": {c: {"label": "not_emulable" if c in bad else "emulable",
                               "reason": "r"} for c in COMP}}


def _run(root, nct, res, report=""):
    d = root / nct
    d.mkdir(parents=True)
    if res is not None:
        (d / "result.json").write_text(json.dumps({"nct_id": nct, **res}))
    (d / "report.md").write_text(report, encoding="utf-8")


def test_ledger_rows_funnel_and_blinding(tmp_path, monkeypatch):
    labels = tmp_path / "emulability.json"
    labels.write_text(json.dumps({"trials": [_trial("A"), _trial("B"), _trial("C"),
                                             _trial("D", bad=("treatment",))]}))
    monkeypatch.setattr(mod, "LABELS", labels)
    run = tmp_path / "mimic-breadth-v9"
    _run(run, "A", {"status": "auto_approved", "analysis": {"hr": 0.42}}, REPORT)
    _run(run, "B", {"status": "stopped", "analysis": None,
                    "stop_reason": "the design failed the audit: A-c"},
         "## Protocol audit: B\n\n**Failed:** A-c\n\n| Check | Result |\n")
    _run(run, "C", None)  # a crash
    _run(run, "D", {"status": "excluded_s8", "analysis": None},
         "## Data Support Gate: AMBER\n")

    s = mod.ledger(run, "breadth")
    by = {r["nct_id"]: r for r in s["trials"]}
    a = by["A"]
    assert a["reached"] == "analysed" and a["audit"] == "passed" and a["gate"] == "AMBER"
    assert a["criteria"] == {"compiled": 1, "not_compiled": 1, "not_emulable": 1}
    assert a["gate_flags"] == ["Protocol concepts", "Feasibility"]
    assert a["reviews"] == {"auto": 1, "rule": 1, "person": 1}
    assert (a["steps"], a["llm_requests"]) == (14, 3)
    assert a["reason"] is None and "estimate" not in a
    assert by["B"]["reached"] == "audit" and by["B"]["audit"] == "A-c"
    assert by["B"]["category"] == "design"
    assert by["C"]["status"] == "no result" and by["C"]["category"] == "software"
    assert by["D"]["reason"] is None and by["D"]["reached"] == "gate"
    assert s["funnel"] == {"design": 4, "compile": 3, "audit": 3, "gate": 2, "analysed": 1}

    md = mod.to_markdown(s)
    assert "SECRET" not in md and "0.42" not in md  # never reads the analysis itself

    e5 = {"Breadth set (secondary, exploratory)": {"trials": [
        {"nct_id": "A", "theta_e": 0.1, "emulation": "1.1 (0.9 to 1.3)", "reference": "RR 1.0",
         "standardized": True, "estimate": False, "regulatory": True, "direction": True}]}}
    a2 = {r["nct_id"]: r for r in mod.ledger(run, "breadth", e5)["trials"]}["A"]
    assert a2["estimate"]["emulation"] == "1.1 (0.9 to 1.3)" and a2["estimate"]["standardized"]
    assert "yes / no / yes / yes" in mod.to_markdown(mod.ledger(run, "breadth", e5))
    assert mod.main([str(run), "--set", "pooled"]) == 2
