"""SCORING item 41's no-change check."""

import importlib.util
import json
from pathlib import Path

spec = importlib.util.spec_from_file_location(
    "check_no_change", Path(__file__).resolve().parents[1] / "eval" / "check_no_change.py")
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)


def _put(root, nct, res):
    (root / nct).mkdir(parents=True)
    if res is not None:
        (root / nct / "result.json").write_text(json.dumps(res))


def test_no_change_check(tmp_path):
    a, b = tmp_path / "v2", tmp_path / "v2.1"
    an = {"estimates": [{"hr": 0.9}], "n": 100}
    _put(a, "NCT1", {"status": "auto_approved", "analysis": an})
    _put(b, "NCT1", {"status": "auto_approved", "analysis": an})
    _put(a, "NCT2", {"status": "stopped", "stop_reason": None, "analysis": None})
    _put(b, "NCT2", {"status": "stopped", "stop_reason": "the design failed the audit: A-a",
                   "analysis": None})
    _put(a, "NCT3", None)
    _put(b, "NCT3", {"status": "auto_approved", "analysis": an})
    lines, bad = mod.check(a, b)
    assert bad == 0 and mod.main([str(a), str(b)]) == 0
    assert any("NCT3  crashed before; now auto_approved (analysed)" in x for x in lines)
    assert any("stop reason now recorded" in x for x in lines)
    _put(a, "NCT4", {"status": "auto_approved", "analysis": an})
    _put(b, "NCT4", {"status": "auto_approved", "analysis": {**an, "n": 99}})
    lines, bad = mod.check(a, b)
    assert bad == 1 and any("DIFFERS in analysis.n" in x for x in lines)
    assert mod.main([str(a), str(b)]) == 1
    assert not any("0.9" in x for x in lines)  # no estimate printed
