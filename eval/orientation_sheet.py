"""Blinded orientation sheet (SCORING item 30): each analysed run's emulated arms beside the
trial's published contrast, with the Concordance agent's own orientation, for a person to
confirm before any estimate is opened.

    uv run python eval/orientation_sheet.py runs/<label> [runs/<label> ...]

Reads only the arm names and whether a run was analysed from ``result.json``; it prints no
estimate, interval, event count or patient count. The person's answers are written to
``eval/reference/orientations_<label>.json`` for ``score_concordance.py --confirm``.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from agentic_tte.agents.concordance import orientation  # noqa: E402

REF = ROOT / "eval" / "reference" / "replay_reference_values.json"


def contrasts() -> dict[str, tuple[str, str]]:
    vals = json.loads(REF.read_text(encoding="utf-8"))["values"]
    return {v["nct_id"]: (v.get("trial") or "", v["contrast"]) for v in vals
            if v.get("s2") == "pass" and v.get("contrast")}  # fmt: skip


def rows(run: Path, refs: dict[str, tuple[str, str]]) -> list[dict]:
    out = []
    for path in sorted(run.glob("NCT*/result.json")):
        r = json.loads(path.read_text(encoding="utf-8"))
        nct = path.parent.name
        if not r.get("analysis") or nct not in refs:
            continue
        trial, contrast = refs[nct]
        t, c = list(r.get("treatment") or []), list(r.get("comparator") or [])
        out.append({"nct_id": nct, "trial": trial, "published": contrast,
                    "treatment": t, "comparator": c,
                    "agent": orientation(contrast, t, c)})  # fmt: skip
    return out


def to_markdown(label: str, rs: list[dict]) -> str:
    lines = [f"## {label}: {len(rs)} analysed trial(s) with a published contrast", "",
             "| Trial | Published contrast (A vs B) | Emulated treatment arm | Emulated "
             "comparator arm | Agent's orientation |", "|---|---|---|---|---|"]
    for r in rs:
        lines.append(f"| {r['nct_id']} {r['trial']} | {r['published']} | "
                     f"{'; '.join(r['treatment']) or '-'} | {'; '.join(r['comparator']) or '-'} "
                     f"| {r['agent']} |")
    lines += ["", "'same': A is the emulated treatment arm and B the comparator; 'reversed': "
              "the other way round. Confirm or correct each row."]
    return "\n".join(lines)


def main(argv: list[str]) -> int:
    if not argv:
        print(__doc__)
        return 2
    refs = contrasts()
    for arg in argv:
        run = Path(arg)
        print(to_markdown(run.name, rows(run, refs)) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
