"""One row per trial: how far the pipeline got, what it decided at each step, and why it stopped.
For the manuscript's per-trial tables and the stage funnel; not a new endpoint.

    uv run python eval/trial_ledger.py runs/<label> --set core|breadth
                                       [--e5 runs/results/e5_agreement_<label>.json] [--out DIR]

Reads each trial's ``result.json`` and ``report.md`` only: status, stop reason, the Protocol
Auditor's result, the Data Support Gate's colour and its non-green checks, the criteria compiled,
the reviews (automatic, rule or person), the Supervisor's step and LLM counts, and the failure
text with its E-C category (item 40's fixed rule, from ``score_emulability``). An estimate and
its agreement appear only when ``--e5`` gives the Concordance agent's scored result: the
ledger never reads the analysis itself, so a run whose estimates are not yet opened stays blind.

Writes ``ledger_<label>.md`` and ``.json`` to ``--out`` (default ``eval/results``; on
Hellbender a folder under ``runs/``). Aggregates and texts only, no data.
"""

from __future__ import annotations

import json
import re
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "eval"))

from emulability import COMPONENTS, LABELS, trial_label  # noqa: E402
from score_emulability import GATE, category, failure_text  # noqa: E402

STAGES = ("design", "compile", "audit", "gate", "analysed")
CRIT = re.compile(r"^\| ([IE]\d+) \((?:inclusion|exclusion)\):.*?\| "
                  r"(compiled|not_compiled|not_emulable) \|", re.M)  # fmt: skip
AUDIT = re.compile(r"^## Protocol audit.*?\n\n\*\*(Passed|Failed:)\*\*([^\n]*)", re.M | re.S)
CHECK = re.compile(r"^\| ([^|]+?) \| (?:🟠 amber|🔴 red) \|", re.M)
USED = re.compile(r"Used: (\d+) steps, (\d+) LLM requests")


def _section(text: str, title: str) -> str:
    """The text of one ``## title`` section, up to the next ``## ``."""
    i = text.find(f"\n## {title}")
    if i < 0:
        return ""
    j = text.find("\n## ", i + 4)
    return text[i:j if j > 0 else None]


def reviews(text: str) -> Counter:
    """Reviews by who decided: ``auto`` (auto-approved), ``rule`` or ``person``."""
    c: Counter = Counter()
    for line in _section(text, "Reviews").splitlines():
        if not line.startswith("|") or line.startswith(("| Stage |", "|---")):
            continue
        cells = [x.strip() for x in line.strip().strip("|").split("|")]
        if len(cells) >= 3:
            c[{"yes": "auto", "rule": "rule"}.get(cells[2], "person")] += 1
    return c


def row(d: Path, t: dict) -> dict:
    res = (json.loads((d / "result.json").read_text(encoding="utf-8"))
           if (d / "result.json").exists() else None)  # fmt: skip
    text = ((d / "report.md").read_text(encoding="utf-8", errors="replace")
            if (d / "report.md").exists() else "")  # fmt: skip
    labels = {c: t["components"][c]["label"] for c in COMPONENTS}
    crit = Counter(s for _, s in CRIT.findall(text))
    audit = AUDIT.search(text)
    gates = GATE.findall(text)
    used = USED.search(text)
    status = res.get("status") if res else "no result"
    analysed = bool(res and res.get("analysis"))
    reached = ("analysed" if analysed else "gate" if gates else "audit" if audit
               else "compile" if crit else "design")  # fmt: skip
    out = {"nct_id": t["nct_id"], "trial": t.get("acronym") or t["title"],
           "label": trial_label(t), "status": status, "reached": reached,
           "criteria": {k: crit.get(k, 0) for k in ("compiled", "not_compiled", "not_emulable")},
           "audit": (None if audit is None else "passed" if audit.group(1) == "Passed"
                     else audit.group(2).strip()),
           "audit_overridden": "**Audit overridden**" in text,
           "gate": gates[-1] if gates else None,
           "gate_flags": CHECK.findall(_section(text, "Data Support Gate")),
           "reviews": dict(reviews(text)),
           "steps": int(used.group(1)) if used else None,
           "llm_requests": int(used.group(2)) if used else None,
           "reason": None, "category": None}  # fmt: skip
    if status != "excluded_s8" and not analysed:
        out["reason"] = failure_text(d, res)
        out["category"] = category(out["reason"], res, labels)
    return out


def ledger(run: Path, which: str, e5: dict | None = None) -> dict:
    lab = json.loads(LABELS.read_text(encoding="utf-8"))
    rows = [row(run / t["nct_id"], t) for t in lab["trials"] if t["set"] == which]
    if e5 is not None:
        name = next((k for k in e5 if k.lower().startswith(which)), None)
        ag = {a["nct_id"]: a for a in (e5[name]["trials"] if name else [])}
        for r in rows:
            a = ag.get(r["nct_id"])
            if a and a.get("theta_e") is not None:
                r["estimate"] = {"emulation": a.get("emulation"), "trial": a.get("reference"),
                                 **{m: bool(a.get(m)) for m in ("standardized", "estimate",
                                                                 "regulatory", "direction")}}
    funnel = {s: sum(STAGES.index(r["reached"]) >= i for r in rows)
              for i, s in enumerate(STAGES)}  # fmt: skip
    return {"run": run.as_posix(), "set": which, "trials": rows, "funnel": funnel,
            "status": dict(Counter(r["status"] for r in rows)),
            "categories": dict(Counter(r["category"] for r in rows if r["category"]))}


def to_markdown(s: dict) -> str:
    lines = [f"# Per-trial ledger: {Path(s['run']).name}, {s['set']} set", "",
             "How far each trial got and why it stopped. Reviews: auto = auto-approved, rule = "
             "decided by a pre-registered rule, person = answered by the user; none is "
             "clinician review.", "",
             "| Trial | Clinician label | Status | Reached | Criteria compiled / not / not "
             "emulable | Audit | Gate (amber or red checks) | Reviews | Why it stopped "
             "(E-C category) | Estimate vs trial (std / est / reg / dir) |",
             "|---|---|---|---|---|---|---|---|---|---|"]  # fmt: skip
    yn = {True: "yes", False: "no"}
    for r in s["trials"]:
        c = r["criteria"]
        audit = (r["audit"] or "–") + (" (overridden)" if r["audit_overridden"] else "")
        gate = (f"{r['gate']}" + (f" ({', '.join(r['gate_flags'])})" if r["gate_flags"] else "")
                if r["gate"] else "–")  # fmt: skip
        rev = ", ".join(f"{k} {v}" for k, v in sorted(r["reviews"].items())) or "–"
        why = "–"
        if r["reason"]:
            text = r["reason"].replace("|", "/")
            why = f"{text[:200]}{'…' if len(text) > 200 else ''} ({r['category']})"
        est = "–"
        if r.get("estimate"):
            e = r["estimate"]
            est = (f"{e['emulation']} vs {e['trial']} ("
                   + " / ".join(yn[e[m]] for m in ("standardized", "estimate", "regulatory",
                                                    "direction")) + ")")  # fmt: skip
        lines.append(f"| {r['nct_id']} {r['trial']} | {r['label'].replace('_', ' ')} | "
                     f"{r['status']} | {r['reached']} | {c['compiled']} / {c['not_compiled']} "
                     f"/ {c['not_emulable']} | {audit} | {gate} | {rev} | {why} | {est} |")
    n = len(s["trials"])
    lines += ["", "## Stage funnel", "", "| Stage reached | Trials |", "|---|---|"]
    lines += [f"| {k} | {v}/{n} |" for k, v in s["funnel"].items()]
    lines += ["", "Status: " + ", ".join(f"{k} {v}" for k, v in sorted(s["status"].items()))
              + ".", "",
              "Why the runs without an analysis stopped (E-C): "
              + (", ".join(f"{k} {v}" for k, v in sorted(s["categories"].items())) or "none")
              + "."]  # fmt: skip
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
    s = ledger(run, which, e5)
    out.mkdir(parents=True, exist_ok=True)
    md = to_markdown(s)
    (out / f"ledger_{run.name}.md").write_text(md, encoding="utf-8")
    (out / f"ledger_{run.name}.json").write_text(json.dumps(s, indent=2), encoding="utf-8")
    sys.stdout.reconfigure(encoding="utf-8")
    print(md)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
