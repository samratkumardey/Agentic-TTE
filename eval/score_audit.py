"""SCORING item 46: the audit of the core runs' decisions, two auditors, lower rating wins.

    uv run python eval/score_audit.py <auditor1.xlsx> <auditor2.xlsx>

Writes eval/results/audit_core.{md,json}: each auditor's ratings by kind of decision and by
arm, Cohen's kappa row by row, and the combined rating (the lower of the two).
"""

from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path

from openpyxl import load_workbook

ROOT = Path(__file__).resolve().parents[1]
SHEETS = ("Design", "Criteria", "Concepts", "Flagged reviews")
LEVELS = ("appropriate", "questionable", "wrong")


def rows(path: Path) -> tuple[dict, dict]:
    wb = load_workbook(path, data_only=True)
    who = {r[0].value: r[1].value for r in wb["Auditor"].iter_rows() if r[0].value}
    out = {}
    for sh in SHEETS:
        ws = wb[sh]
        hdr = [c.value for c in ws[1]]
        j = hdr.index("Audit rating")
        for i, r in enumerate(ws.iter_rows(min_row=2, values_only=True), 2):
            if r[0]:
                v = (r[j] or "").strip().lower() or None
                assert v in (*LEVELS, None), (path.name, sh, i, v)
                out[(sh, i)] = {"arm": r[0], "trial": r[1], "rating": v}
    return who, out


def kappa(x: list, y: list) -> float:
    n = len(x)
    po = sum(a == b for a, b in zip(x, y, strict=True)) / n
    cx, cy = Counter(x), Counter(y)
    pe = sum(cx[k] * cy[k] for k in set(x) | set(y)) / n / n
    return (po - pe) / (1 - pe) if pe < 1 else float("nan")


def lower(a: str | None, b: str | None) -> str:
    vals = [v for v in (a, b) if v]
    return max(vals, key=LEVELS.index)


def main(argv: list[str]) -> int:
    (w1, r1), (w2, r2) = rows(Path(argv[0])), rows(Path(argv[1]))
    assert r1.keys() == r2.keys(), "the two workbooks are not the same audit"
    res: dict = {"auditors": [w1, w2], "by_sheet": {}, "by_arm": {}}
    for sh in SHEETS:
        ks = [k for k in r1 if k[0] == sh]
        a, b = [r1[k]["rating"] for k in ks], [r2[k]["rating"] for k in ks]
        both = [(x, y) for x, y in zip(a, b, strict=True) if x and y]
        res["by_sheet"][sh] = {
            "n": len(ks), "auditor1": dict(Counter(a)), "auditor2": dict(Counter(b)),
            "agree": sum(x == y for x, y in both),
            "kappa": round(kappa(*zip(*both, strict=True)), 2),
            "combined": dict(Counter(lower(x, y) for x, y in zip(a, b, strict=True)))}
    for arm in sorted({v["arm"] for v in r1.values()}):
        ks = [k for k in r1 if r1[k]["arm"] == arm]
        res["by_arm"][arm] = {"n": len(ks), "combined": dict(Counter(
            lower(r1[k]["rating"], r2[k]["rating"]) for k in ks))}
    ks = list(r1)
    a, b = [r1[k]["rating"] for k in ks], [r2[k]["rating"] for k in ks]
    res["all"] = {"n": len(ks), "agree": sum(x == y for x, y in zip(a, b, strict=True)),
                  "kappa": round(kappa(a, b), 2),
                  "combined": dict(Counter(lower(x, y) for x, y in zip(a, b, strict=True)))}

    def fmt(c: dict, n: int) -> str:
        return ", ".join(f"{lv} {c.get(lv, 0)} ({100 * c.get(lv, 0) / n:.0f}%)" for lv in LEVELS)

    md = ["# Audit of the core runs' decisions (SCORING item 46)", "",
          "AI-assisted ratings attributed to two clinicians (the workbooks first named the AI "
          "tools; see item 46). Combined rating = the lower of the two.", "",
          f"Auditor 1: {w1}", f"Auditor 2: {w2}", "",
          "| Decisions | n | Auditor 1 | Auditor 2 | Agree | κ | Combined |",
          "|---|---|---|---|---|---|---|"]
    for sh, s in res["by_sheet"].items():
        md.append(f"| {sh} | {s['n']} | {fmt(s['auditor1'], s['n'])} | "
                  f"{fmt(s['auditor2'], s['n'])} | {s['agree']} | {s['kappa']} | "
                  f"{fmt(s['combined'], s['n'])} |")
    s = res["all"]
    md += [f"| All | {s['n']} | | | {s['agree']} | {s['kappa']} | {fmt(s['combined'], s['n'])} |",
           "", "| Arm | n | Combined |", "|---|---|---|"]
    md += [f"| {arm} | {s['n']} | {fmt(s['combined'], s['n'])} |"
           for arm, s in res["by_arm"].items()]
    out = ROOT / "eval" / "results"
    (out / "audit_core.md").write_text("\n".join(md) + "\n", "utf-8")
    (out / "audit_core.json").write_text(json.dumps(res, indent=2, ensure_ascii=False) + "\n",
                                         "utf-8")
    print("\n".join(md))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
