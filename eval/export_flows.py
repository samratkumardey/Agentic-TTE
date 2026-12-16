"""Agent flows and case-study reports for the manuscript (supplement figures and showcases).

On Hellbender, from the repository root (reads checkpoints; writes one JSON under runs/):

    uv run python eval/export_flows.py --out runs/results/flows_export.json

For every trial in each scored run it writes the Supervisor's routes (from node, to node,
reason), the review records, the final status and stop reason. For the case-study trials it
also writes the run's report (report.md), which holds only aggregates, suppressed counts and
the estimates already reported in the paper. No patient rows, no database connection.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

ROOT = Path(__file__).resolve().parents[1]
RUNS = ("mimic-autonomous-2", "mimic-secondary", "mimic-breadth-v1", "mimic-breadth-v2",
        "mimic-breadth-v1.1", "mimic-breadth-v2.1")
CASES = ("NCT05277896", "NCT04010630")  # RSI and BICARICU-2, the paper's illustrative examples


def export(out: Path, base: Path = ROOT / "runs", runs=RUNS, cases=CASES) -> dict:
    from export_designs import final_state

    res: dict = {"runs": {}, "cases": cases}
    for run in runs:
        trials = {}
        for d in sorted(p for p in (base / run).glob("NCT*") if p.is_dir()):
            st = final_state(d)
            if st is None:
                continue
            t = {"status": st.get("status"), "stop_reason": st.get("stop_reason") or "",
                 "routes": [{k: r.get(k) for k in ("step", "after", "to", "reason")}
                            for r in st.get("routes") or []],
                 "reviews": [{k: r.get(k) for k in ("stage", "auto", "decision")}
                             for r in st.get("reviews") or []],
                 "gate": (st.get("gate") or {}).get("status"),
                 "llm_calls": st.get("llm_calls") or 0}
            if d.name in cases and (d / "report.md").exists():
                t["report_md"] = (d / "report.md").read_text("utf-8")
            trials[d.name] = t
        res["runs"][run] = trials
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(res, indent=2, ensure_ascii=False, default=str) + "\n", "utf-8")
    n = sum(len(v) for v in res["runs"].values())
    r = sum(len(t["routes"]) for v in res["runs"].values() for t in v.values())
    print(f"{len(res['runs'])} runs, {n} trial runs, {r} routes -> {out}")
    return res


if __name__ == "__main__":
    argv = sys.argv[1:]
    export(Path(argv[argv.index("--out") + 1]) if "--out" in argv
           else ROOT / "runs" / "results" / "flows_export.json")
