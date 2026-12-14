"""SCORING.md item 40, E-B to E-D: whether the pipeline made the right decision for each trial,
against the clinician's emulability labels (E-A, ``eval/reference/emulability.json``).

    uv run python eval/score_emulability.py runs/<label> --set core|breadth
                                            [--e5 runs/results/e5_agreement_<label>.json]
                                            [--out DIR]

- E-B: each trial's run is a pass (an analysed result) or a refusal (no analysis, blocked,
  stopped, or no result at all); ``excluded_s8`` is reported apart. Against the label it is a
  correct pass, correct refusal, wrong refusal or wrong pass, with sensitivity and specificity
  (exact 95% intervals). The Data Support Gate is scored the same way on its own decision
  (red against amber or green), for the runs that reached it.
- E-C: every refusal gets one category by the fixed rule in ``category`` (below), from the
  run's own failure text; a refusal the rule cannot place is shown as "unclassified" with its
  text, never placed by judgement.
- E-D (with ``--e5``): the Concordance agent's R4 results among the trials labelled emulable,
  with refusals counted as disagreement and among the analysed ones only.

Writes ``emulability_<label>.md`` and ``.json`` to ``--out`` (default ``eval/results``; on
Hellbender a folder under ``runs/``). Aggregates and failure texts only, no data.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "eval"))

from emulability import COMPONENTS, LABELS, trial_label  # noqa: E402

from agentic_tte.agents.concordance import clopper_pearson  # noqa: E402

# E-C's rule, by words in the run's failure text (fixed 2026-12-14, before E-C was computed).
NAMES = {
    "treatment": r"treatment|strateg|\barms?\b|exposure|initiat",
    "comparator": r"comparator|control|placebo",
    "primary_outcome": r"outcome|death|mortality|survival|event",
    "population_time_zero": r"eligib|criteri|inclusion|exclusion|time zero|population|cohort",
}
UNREPRESENTED = r"not compiled|unmappable|no (approved )?concept|no analysis frame|not emulable"
DESIGN = r"audit|design|gate|feasib|missing|balance|positivity|rule"
GATE = re.compile(r"Data Support Gate: (GREEN|AMBER|RED)")


def failure_text(run: Path, res: dict | None) -> str:
    """The run's own words for why it has no analysis: the stop reason, the gate's red checks
    and the report's skipped-analysis notes."""
    if res is None:
        return "no result.json: the run stopped with an error"
    parts = [res.get("stop_reason") or ""]
    rep = run / "report.md"
    if rep.exists():
        for line in rep.read_text(encoding="utf-8", errors="replace").splitlines():
            if "🔴" in line or "no analysis frame" in line or "skipped" in line:
                parts.append(line.strip())
    return " | ".join(p for p in parts if p) or f"no stated reason (status {res.get('status')})"


def category(text: str, res: dict | None, labels: dict[str, str]) -> str:
    """E-C, in this order: software (no result), data limitation (the text names a component
    labelled not emulable), expressibility (it names an emulable component that could not be
    represented), design (every component is emulable and the audit, gate or a design rule
    stopped the run); otherwise unclassified."""
    if res is None or res.get("status") in (None, "running"):
        return "software"
    low = text.lower()
    named = {c for c, rx in NAMES.items() if re.search(rx, low)}
    if any(labels[c] == "not_emulable" for c in named):
        return "data limitation"
    if re.search(UNREPRESENTED, low) and any(labels[c] == "emulable" for c in named):
        return "expressibility"
    if all(v == "emulable" for v in labels.values()) and re.search(DESIGN, low):
        return "design"
    return "unclassified"


def _rate(k: int, n: int) -> str:
    if n == 0:
        return "– (0 trials)"
    lo, hi = clopper_pearson(k, n)
    return f"{k}/{n} ({100 * k / n:.0f}%, exact 95% CI {100 * lo:.0f}–{100 * hi:.0f}%)"


def decisions(rows: list[dict], key: str) -> dict:
    """The four counts and sensitivity/specificity of one decision (``pass`` or ``gate``)."""
    c = {"correct pass": 0, "correct refusal": 0, "wrong refusal": 0, "wrong pass": 0}
    for r in rows:
        if r[key] is None:
            continue
        em = r["label"] == "emulable"
        c[("correct " if r[key] == em else "wrong ")
          + ("pass" if r[key] else "refusal")] += 1  # fmt: skip
    pos = c["correct pass"] + c["wrong refusal"]
    neg = c["correct refusal"] + c["wrong pass"]
    return {"counts": c, "sensitivity": (c["correct pass"], pos),
            "specificity": (c["correct refusal"], neg)}  # fmt: skip


def score(run: Path, which: str, e5: dict | None = None) -> dict:
    lab = json.loads(LABELS.read_text(encoding="utf-8"))
    trials = [t for t in lab["trials"] if t["set"] == which]
    rows = []
    for t in trials:
        d = run / t["nct_id"]
        res = (json.loads((d / "result.json").read_text(encoding="utf-8"))
               if (d / "result.json").exists() else None)  # fmt: skip
        labels = {c: t["components"][c]["label"] for c in COMPONENTS}
        status = res.get("status") if res else "no result"
        rep = d / "report.md"
        gates = GATE.findall(rep.read_text(encoding="utf-8", errors="replace")) \
            if rep.exists() else []  # fmt: skip
        row = {"nct_id": t["nct_id"], "trial": t.get("acronym") or t["title"],
               "label": trial_label(t), "status": status, "excluded_s8": status == "excluded_s8",
               "pass": None, "gate": None, "category": None, "reason": None}  # fmt: skip
        if not row["excluded_s8"]:
            row["pass"] = bool(res and res.get("analysis"))
            row["gate"] = (gates[-1] != "RED") if gates else None
            if not row["pass"]:
                row["reason"] = failure_text(d, res)
                row["category"] = category(row["reason"], res, labels)
        rows.append(row)
    out = {"run": run.as_posix(), "set": which, "trials": rows,
           "decision": decisions(rows, "pass"), "gate": decisions(rows, "gate")}
    refusals = [r for r in rows if r["pass"] is False]
    out["categories"] = {k: sum(r["category"] == k for r in refusals)
                         for k in ("data limitation", "expressibility", "design", "software",
                                   "unclassified")}  # fmt: skip
    out["stated_reason"] = (sum(r["category"] != "unclassified" for r in refusals),
                            len(refusals))
    if e5 is not None:
        name = next((k for k in e5 if k.lower().startswith(which)), None)
        ag = {r["nct_id"]: r for r in (e5[name]["trials"] if name else [])}
        em = [ag[r["nct_id"]] for r in rows
              if r["label"] == "emulable" and not r["excluded_s8"] and r["nct_id"] in ag]
        done = [a for a in em if a.get("theta_e") is not None]
        out["e_d"] = {m: {"all_emulable": (sum(bool(a.get(m)) for a in em), len(em)),
                          "analysed_emulable": (sum(bool(a.get(m)) for a in done), len(done))}
                      for m in ("standardized", "estimate", "regulatory", "direction")}
    return out


def to_markdown(s: dict) -> str:
    lines = [f"# Right decision per trial (SCORING.md item 40): {Path(s['run']).name}, "
             f"{s['set']} set", "",
             "Secondary endpoints, reported beside the primary R4 result and never instead of "
             "it. Reference: the clinician's emulability labels (E-A).", "",
             "| Trial | Clinician label | Run status | Decision | E-C category | Failure text |",
             "|---|---|---|---|---|---|"]
    for r in s["trials"]:
        if r["excluded_s8"]:
            dec = "excluded (S8), reported apart"
        else:
            em = r["label"] == "emulable"
            dec = ("correct " if r["pass"] == em else "wrong ") + (
                "pass" if r["pass"] else "refusal")
        text = (r["reason"] or "").replace("|", "/")
        text = text[:220] + ("…" if len(text) > 220 else "")
        lines.append(f"| {r['nct_id']} {r['trial']} | {r['label'].replace('_', ' ')} | "
                     f"{r['status']} | {dec} | {r['category'] or '–'} | {text or '–'} |")
    for key, title in (("decision", "E-B: the pipeline's decision"),
                       ("gate", "E-B: the Data Support Gate's own decision (runs that "
                                "reached it)")):  # fmt: skip
        d = s[key]
        c = d["counts"]
        lines += ["", f"## {title}", "",
                  f"Correct pass {c['correct pass']}, correct refusal {c['correct refusal']}, "
                  f"wrong refusal {c['wrong refusal']}, wrong pass {c['wrong pass']}.", "",
                  f"- Sensitivity (passes among emulable trials): {_rate(*d['sensitivity'])}",
                  f"- Specificity (refusals among trials not emulable): "
                  f"{_rate(*d['specificity'])}"]
    k, n = s["stated_reason"]
    lines += ["", "## E-C: why each refusal happened", "",
              ", ".join(f"{k2} {v}" for k2, v in s["categories"].items()) + ".", "",
              f"Refusals with a stated reason the rule could place: {k}/{n}."]
    if "e_d" in s:
        lines += ["", "## E-D: agreement with the RCT among trials labelled emulable", "",
                  "| Measure | Refusals count as disagreement | Analysed emulable trials only |",
                  "|---|---|---|"]
        for m, v in s["e_d"].items():
            lines.append(f"| {m} | {_rate(*v['all_emulable'])} | "
                         f"{_rate(*v['analysed_emulable'])} |")
        lines += ["", "RCT agreement is a benchmark, not a truth: MIMIC-IV patients differ "
                      "from trial patients."]
    return "\n".join(lines) + "\n"


def _opt(argv: list[str], name: str) -> str | None:
    if name in argv:
        i = argv.index(name)
        val = argv[i + 1]
        del argv[i:i + 2]
        return val
    return None


def main(argv: list[str]) -> int:
    argv = list(argv)
    which = (_opt(argv, "--set") or "").lower()
    e5p = _opt(argv, "--e5")
    out = Path(_opt(argv, "--out") or ROOT / "eval" / "results")
    if len(argv) != 1 or which not in ("core", "breadth"):
        print(__doc__)
        return 2
    run = Path(argv[0])
    e5 = json.loads(Path(e5p).read_text(encoding="utf-8")) if e5p else None
    s = score(run, which, e5)
    out.mkdir(parents=True, exist_ok=True)
    md = to_markdown(s)
    (out / f"emulability_{run.name}.md").write_text(md, encoding="utf-8")
    (out / f"emulability_{run.name}.json").write_text(json.dumps(s, indent=2), encoding="utf-8")
    sys.stdout.reconfigure(encoding="utf-8")
    print(md)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
