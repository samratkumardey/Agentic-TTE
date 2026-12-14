"""eval/compare_arms.py compares one set at a time: core (item 38) or breadth (item 39)."""

import importlib.util
import json
from pathlib import Path

spec = importlib.util.spec_from_file_location(
    "compare_arms", Path(__file__).resolve().parents[1] / "eval" / "compare_arms.py")
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)


def _row(nct, ok):
    return {"nct_id": nct, "reference": "x", "scored": ok, "standardized": ok,
            "orientation": "same"}


def _e5(path, core, breadth):
    path.write_text(json.dumps({
        "Core set (primary agreement set)": {"trials": core},
        "Breadth set (secondary, exploratory)": {"trials": breadth}}))


def test_breadth_set_is_compared_alone(tmp_path):
    a, b = tmp_path / "e5_agreement_v1.json", tmp_path / "e5_agreement_v2.json"
    _e5(a, [_row("C1", True)], [_row("B1", False), _row("B2", False)])
    _e5(b, [_row("C1", True)], [_row("B1", True), _row("B2", False)])
    assert mod.main([str(a), str(b), "--set", "breadth", "--out", str(tmp_path)]) == 0
    res = json.loads((tmp_path / "arms_v1_vs_v2.json").read_text())["comparisons"]
    assert list(res) == ["Breadth set (secondary, exploratory)"]
    assert "item 39" in (tmp_path / "arms_v1_vs_v2.md").read_text(encoding="utf-8")
    assert mod.main([str(a), str(b), "--out", str(tmp_path)]) == 0  # default stays core
    res = json.loads((tmp_path / "arms_v1_vs_v2.json").read_text())["comparisons"]
    assert list(res) == ["Core set (primary agreement set)"]
    assert mod.main([str(a), str(b), "--set", "pooled"]) == 2
