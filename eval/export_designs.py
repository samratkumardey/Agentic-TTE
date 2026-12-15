"""Export each trial's final target-trial design from a Replay run (protocol only).

Usage (from the repository root; on Hellbender write under runs/):
    python eval/export_designs.py runs/<run> [--out runs/results]

For every ``runs/<run>/<NCT>/checkpoints.sqlite`` it reads the run's last state and writes
``designs_<run>.json`` and ``designs_<run>.tex`` (LaTeX longtable rows): the protocol as the
run used it, after repair and the reviews, element by element (Hernán and Robins):
eligibility, treatment strategies, time zero, grace period, follow-up and outcome, causal
contrast and estimand, confounders. No patient rows and no counts: protocol text only.
"""

from __future__ import annotations

import json
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CONFIG = {"configurable": {"thread_id": "replay"}}
PAPER_NAMES = {  # the names the manuscript uses (sections/trials.tex)
    "NCT00299650": "ACURASYS", "NCT00318942": "CRISTAL", "NCT00625209": "APROCCHSS",
    "NCT00935168": "CHEST", "NCT01448109": "ADRENAL", "NCT01636089": "HYDRAREA",
    "NCT02476253": "BICAR-ICU", "NCT02517489": "CAPE COD", "NCT02568722": "STARRT-AKI",
    "NCT02643381": "EvK", "NCT03637205": "ECLS-SHOCK", "NCT03680274": "LOVIT",
    "NCT02467621": "SUP-ICU", "NCT05277896": "RSI", "NCT00314704": "SOAP II",
    "NCT03096314": "VIOLET", "NCT02509078": "ROSE", "NCT04010630": "BICARICU-2",
    "NCT03872011": "Lyu et al.", "NCT00148278": "CATS", "NCT01760967": "DESIRE",
    "NCT01284452": "Tongyoo et al.",
}


def final_state(trial_dir: Path) -> dict | None:
    """The last checkpointed state of a run (the graph's channel values), or None."""
    db = trial_dir / "checkpoints.sqlite"
    if not db.exists():
        return None
    from langgraph.checkpoint.sqlite import SqliteSaver

    conn = sqlite3.connect(f"file:{db.as_posix()}?mode=ro", uri=True, check_same_thread=False)
    try:
        tup = SqliteSaver(conn).get_tuple(CONFIG)
    finally:
        conn.close()
    return dict(tup.checkpoint.get("channel_values", {})) if tup else None


def _dur(d: dict | None) -> str:
    if not d:
        return "none"
    amount = d.get("amount")
    amount = int(amount) if amount is not None and float(amount).is_integer() else amount
    return f"{amount} {d.get('unit')}{'s' if amount != 1 else ''}"


def summarise(p: dict, status: str | None = None, spec: dict | None = None) -> dict:
    """One trial's design, element by element, from a protocol dict and, when the run reached
    concept review, the compile spec it used (time zero as compiled)."""
    arms = p.get("treatment_strategies") or []

    def arm(a: dict) -> str:
        comps = [c["concept"]["name"] for c in a.get("components") or [] if c.get("concept")]
        return a.get("description") or ", ".join(comps) or a.get("label") or "?"

    elig = p.get("eligibility") or []
    tz = p.get("time_zero") or {}
    fu = p.get("follow_up") or {}
    out = next((o for o in p.get("outcomes") or [] if o.get("primary")), None) or {}
    plan = p.get("analysis_plan") or {}
    conf = (p.get("assignment") or {}).get("confounders") or []
    def graces(comparator: bool) -> str:
        return ", ".join(sorted({_dur(a.get("grace_period")) for a in arms
                                 if bool(a.get("is_comparator")) == comparator})) or "–"

    tz_text, tz_origin = tz.get("anchor_event"), tz.get("origin")
    if spec and spec.get("time_zero"):  # the time zero the compiler used (tz-v1 or reviewed)
        note = (spec["time_zero"].get("note") or "").split(": ", 1)
        tz_origin = "rule" if note[0].startswith("tz-") else "reviewer"
        after = [e.get("note") or "" for e in spec.get("time_zero_after") or []]
        tz_text = f"first {note[-1]}" + (f", then {'; '.join(after)}" if after else "")
    return {
        "nct_id": (p.get("source") or {}).get("nct_id"),
        "status": status,
        "treatment": [arm(a) for a in arms if not a.get("is_comparator")],
        "comparator": [arm(a) for a in arms if a.get("is_comparator")],
        "inclusion": sum(e.get("kind") == "inclusion" for e in elig),
        "exclusion": sum(e.get("kind") == "exclusion" for e in elig),
        "time_zero": tz_text,
        "time_zero_origin": tz_origin,
        "time_zero_protocol": tz.get("anchor_event"),
        "grace_period": f"{graces(False)} vs {graces(True)}",
        # the compiler's order: the primary outcome's horizon, then follow_up's
        "horizon": _dur(out.get("horizon") or fu.get("horizon")),
        "outcome": out.get("name"),
        "contrast": p.get("causal_contrast"),
        "estimand": plan.get("estimand"),
        "confounders": len(conf),
        "immortal_time": plan.get("immortal_time_handling"),
        "protocol_version": p.get("version"),
    }


def _tex(s: str | None, cut: int | None = None) -> str:
    s = (s or "–").replace("\n", " ").strip()
    if cut and len(s) > cut:
        s = s[:cut].rsplit(" ", 1)[0] + "…"
    for a, b in (("\\", "\\textbackslash{}"), ("&", "\\&"), ("%", "\\%"), ("$", "\\$"),
                 ("#", "\\#"), ("_", "\\_"), ("{", "\\{"), ("}", "\\}"), ("~", "\\~{}"),
                 (">=", "$\\geq$"), ("<=", "$\\leq$")):
        s = s.replace(a, b)
    return s


def to_tex(rows: list[dict], names: dict[str, str]) -> str:
    out = []
    for r in rows:
        name = names.get(r["nct_id"], r["nct_id"])
        out.append(" & ".join([
            f"{_tex(name)}",
            f"{_tex('; '.join(r['treatment']), 60)} vs {_tex('; '.join(r['comparator']), 60)}",
            f"{r['inclusion']} incl., {r['exclusion']} excl.",
            f"{_tex(r['time_zero'], 110)} ({_tex(r['time_zero_origin'])})",
            _tex(r["grace_period"]),
            f"{_tex(r['outcome'], 50)}, {_tex(r['horizon'])}",
            f"{_tex(r['contrast'])}; {_tex(r['estimand'])}; {r['confounders']} confounders",
        ]) + " \\\\")
    return "\n".join(out) + "\n"


def main(argv: list[str]) -> int:
    argv = list(argv)
    out = ROOT / "eval" / "results"
    if "--out" in argv:
        i = argv.index("--out")
        out = Path(argv[i + 1])
        del argv[i:i + 2]
    if len(argv) != 1:
        print(__doc__)
        return 2
    run = Path(argv[0])
    sys.path.insert(0, str(ROOT / "eval"))
    from emulability import LABELS  # the trial list with acronyms (as the ledger uses)

    lab = json.loads(LABELS.read_text(encoding="utf-8")) if LABELS.exists() else {}
    names = {**{t["nct_id"]: t["acronym"] for t in lab.get("trials", []) if t.get("acronym")},
             **PAPER_NAMES}  # the manuscript's names win
    rows = []
    for d in sorted(x for x in run.iterdir() if x.is_dir()):
        st = final_state(d)
        if not st or not st.get("protocol"):
            rows.append({"nct_id": d.name, "status": "no protocol in the checkpoint"})
            continue
        rows.append(summarise(st["protocol"], st.get("status"), st.get("spec")))
    good = [r for r in rows if "treatment" in r]
    out.mkdir(parents=True, exist_ok=True)
    (out / f"designs_{run.name}.json").write_text(json.dumps(rows, indent=2), "utf-8")
    (out / f"designs_{run.name}.tex").write_text(to_tex(good, names), "utf-8")
    print(f"{len(good)}/{len(rows)} trials -> {out}/designs_{run.name}.json and .tex")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
