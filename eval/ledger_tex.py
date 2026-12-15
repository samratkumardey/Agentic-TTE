"""The trial ledgers (``eval/trial_ledger.py``) as LaTeX table rows for the manuscript's
supplement. Reads ``ledger_<run>.json`` files and writes ``ledger_<run>.tex`` beside the
manuscript, one row per trial. Aggregates and texts only, no data.

    uv run python eval/ledger_tex.py <ledger_*.json>... [--out manuscript/latex/tables]
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "eval"))

from export_designs import PAPER_NAMES, _tex  # noqa: E402

STATUS = {"done": "analysed", "auto_approved": "analysed", "signed_off": "analysed"}
EMOJI = re.compile("[\U0001F300-\U0001FAFF\u2600-\u27BF]")


def clean(text: str | None) -> str | None:
    """The failure text as one line: report-table pipes and bullets become '; ', status
    symbols go, and the reviewer is named by role."""
    if not text:
        return text
    text = EMOJI.sub("", text).replace("SKD (Samrat Kumar Dey)", "the investigator")
    parts = [p.strip().lstrip("-").strip() for p in re.split(r"\||\n", text)]
    return "; ".join(p for p in parts if p).replace(":; ", ": ")


def _reviews(r: dict) -> str:
    rv = r.get("reviews") or {}
    return ", ".join(f"{n} {k}" for k, n in sorted(rv.items())) or "–"


def _estimate(r: dict) -> str:
    e = r.get("estimate")
    if not e:
        return ""
    agree = [m[:3] for m in ("standardized", "estimate", "regulatory", "direction") if e.get(m)]
    return f"; {_tex(str(e.get('emulation')))} ({'/'.join(agree) or 'no agreement'})"


def rows(ledger: dict) -> str:
    out = []
    for r in ledger["trials"]:
        crit = r.get("criteria") or {}
        gate = r.get("gate") or "–"
        flags = r.get("gate_flags") or []
        gate += f" ({_tex('; '.join(f.strip() for f in flags), 60)})" if flags else ""
        audit = r.get("audit") or "–"
        if r.get("audit_overridden"):
            audit += ", overridden"
        status = r.get("status") or "–"
        status = STATUS.get(status, status)
        if status == "analysed" and r.get("reached") != "analysed":
            status = "no analysis"
        reason = clean(r.get("reason"))
        why = (f"{_tex(r.get('category'))}: {_tex(reason, 110)}" if reason
               else "–") + _estimate(r)
        steps = (f"{r['steps']} / {r['llm_requests']}" if r.get("steps") is not None else "–")
        out.append(" & ".join([
            _tex(PAPER_NAMES.get(r["nct_id"], r.get("trial"))),
            _tex((r.get("label") or "").replace("_", " ")),
            f"{_tex(status)} ({_tex(r.get('reached'))})",
            "/".join(str(crit.get(k, 0)) for k in ("compiled", "not_compiled", "not_emulable")),
            _tex(audit), gate, _tex(_reviews(r)), steps, why,
        ]) + " \\\\")
    return "\n".join(out) + "\n"


def main(argv: list[str]) -> int:
    argv = list(argv)
    out = ROOT / "manuscript" / "latex" / "tables"
    if "--out" in argv:
        i = argv.index("--out")
        out = Path(argv[i + 1])
        del argv[i:i + 2]
    if not argv:
        print(__doc__)
        return 2
    out.mkdir(parents=True, exist_ok=True)
    for p in map(Path, argv):
        ledger = json.loads(p.read_text(encoding="utf-8"))
        dest = out / f"{p.stem}.tex"
        dest.write_text(f"% eval/ledger_tex.py {p.name}\n" + rows(ledger), encoding="utf-8")
        print(f"{len(ledger['trials'])} trials -> {dest}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
