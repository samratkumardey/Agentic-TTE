"""The blinded orientation sheet shows arms and contrasts, never an estimate."""

import importlib.util
import json
from pathlib import Path

spec = importlib.util.spec_from_file_location(
    "orientation_sheet", Path(__file__).resolve().parents[1] / "eval" / "orientation_sheet.py")
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)


def test_sheet_is_blind(tmp_path, capsys):
    run = tmp_path / "mimic-breadth-v2"
    analysis = {"primary": {"hr": 0.7531, "lower": 0.6012, "upper": 0.9437}, "n_analysed": 4321,
                "events": 987, "risk_measures": {"rd": -3.21}}
    for nct, an in (("NCT1", analysis), ("NCT2", None)):
        (run / nct).mkdir(parents=True)
        (run / nct / "result.json").write_text(json.dumps({
            "nct_id": nct, "status": "auto_approved", "treatment": ["A", "drug a"],
            "comparator": ["Control"], "analysis": an}))
    refs = {"NCT1": ("T1", "drug a vs control"), "NCT2": ("T2", "x vs y")}
    rs = mod.rows(run, refs)
    assert [r["nct_id"] for r in rs] == ["NCT1"]  # only analysed runs
    assert rs[0]["agent"] == "same"
    md = mod.to_markdown(run.name, rs)
    for secret in ("0.75", "0.60", "0.94", "4321", "987", "3.21"):
        assert secret not in md
    assert "drug a vs control" in md and "Control" in md
