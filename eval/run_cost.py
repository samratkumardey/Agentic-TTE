"""Per-trial drafting cost from a Phase 0 run: wall time, LLM calls and tokens.

    uv run python eval/run_cost.py runs/exit-H100-final [--out eval/results]

Wall time per trial runs from the model unload that starts the trial (an ``/api/generate``
request in ``ollama.log``; the run unloads the model before every trial) to the next one, and
to ``finished`` in ``manifest.txt`` for the last trial. Calls and tokens come from each
trial's ``[llm]`` log line (calls include cache hits). Writes ``run_cost_<run>.md`` and
``manuscript/latex/tables/run_cost.tex`` (rows for qwen3:32b, then a total row per arm).
"""

from __future__ import annotations

import datetime as dt
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ARMS = [("qwen3_32b", "qwen3:32b"), ("alibayram_medgemma_27b", "medgemma:27b"),
        ("gpt-oss_20b", "gpt-oss:20b"), ("gpt-oss_20b-low", "gpt-oss:20b low")]
NAMES = {"NCT03872011": "Lyu et al."}
LLM = re.compile(r"\[llm\] calls=(\d+) cache_hits=(\d+) prompt_tokens=(\d+) "
                 r"completion_tokens=(\d+)")
GIN = re.compile(r"\[GIN\] (\S+ - \S+) \|.*POST\s+\"/api/generate\"")


def arm_cost(d: Path) -> list[dict]:
    man = (d / "manifest.txt").read_text("utf-8")
    order = re.search(r"trials=(.*)", man).group(1).split()
    end = dt.datetime.fromisoformat(re.search(r"finished=(\S+)", man).group(1))
    starts = [dt.datetime.strptime(m.group(1), "%Y/%m/%d - %H:%M:%S")
              for m in map(GIN.match, (d / "ollama.log").read_text(errors="ignore").splitlines())
              if m]
    if len(starts) != len(order):
        raise SystemExit(f"{d}: {len(starts)} unloads for {len(order)} trials")
    bounds = starts + [end.replace(tzinfo=None)]
    rows = []
    for i, n in enumerate(order):
        calls, hits, pt, ct = map(int, LLM.search((d / f"{n}.log").read_text("utf-8")).groups())
        rows.append({"nct": n, "min": (bounds[i + 1] - bounds[i]).total_seconds() / 60,
                     "calls": calls, "hits": hits, "prompt": pt, "completion": ct})
    return rows


def main(argv: list[str]) -> int:
    run = Path(argv[0])
    out = Path(argv[argv.index("--out") + 1]) if "--out" in argv else ROOT / "eval" / "results"
    cost = {a: arm_cost(run / a / "rep1") for a, _ in ARMS if (run / a / "rep1").exists()}
    md = [f"# Drafting cost per trial ({run.name}, replicate 1)", "",
          "| Arm | Trial | Wall time (min) | LLM calls | Cache hits | Prompt tokens | "
          "Completion tokens |", "|---|---|---|---|---|---|---|"]
    tex = []
    for a, label in ARMS:
        if a not in cost:
            continue
        rows = sorted(cost[a], key=lambda r: r["nct"])
        for r in rows:
            md.append(f"| {label} | {NAMES.get(r['nct'], r['nct'])} | {r['min']:.1f} | "
                      f"{r['calls']} | {r['hits']} | {r['prompt']:,} | {r['completion']:,} |")
            if a == "qwen3_32b":
                tex.append(f"{NAMES.get(r['nct'], r['nct'])} & {r['min']:.1f} & {r['calls']} & "
                           f"{r['prompt']:,} & {r['completion']:,} \\\\".replace(",", "{,}"))
        t = {k: sum(r[k] for r in rows) for k in ("min", "calls", "hits", "prompt", "completion")}
        md.append(f"| {label} | **total** | {t['min']:.1f} | {t['calls']} | {t['hits']} | "
                  f"{t['prompt']:,} | {t['completion']:,} |")
        if a == "qwen3_32b":
            tex.append("\\midrule")
        tex.append(f"\\textit{{{label}, all 10}} & {t['min']:.1f} & {t['calls']} & "
                   f"{t['prompt']:,} & {t['completion']:,} \\\\".replace(",", "{,}"))
    (out / f"run_cost_{run.name}.md").write_text("\n".join(md) + "\n", "utf-8")
    (ROOT / "manuscript" / "latex" / "tables" / "run_cost.tex").write_text(
        "\n".join(tex) + "\n", "utf-8")
    print("\n".join(md))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
