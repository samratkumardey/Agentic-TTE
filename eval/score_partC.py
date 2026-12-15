"""Part C: each drafted TTE element against the adjudicated gold (SCORING part C, item 45).

    uv run python eval/score_partC.py runs/exit-H100-final [--out eval/results]

Writes ``<out>/partC_<run>.md`` and ``.json`` and the blinded time-zero rating sheet
``eval/gold/time_zero_rating.xlsx`` (with its key ``time_zero_rating_key.json``); time zero is
never scored automatically.
"""

from __future__ import annotations

import json
import random
import sys
from collections import Counter
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.worksheet.datavalidation import DataValidation

sys.path.insert(0, str(Path(__file__).parent))
import phase0_scoring as sc  # noqa: E402
import score_gold as sg  # noqa: E402
from compare_references import HOURS, lenient  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
GOLD = ROOT / "eval" / "gold"
LEVELS = ("correct", "partly", "wrong", "missing")
ELEMENTS = ("eligibility", "eligibility_relaxed", "treatment_strategies",
            "follow_up", "outcomes", "causal_contrast",
            "assignment", "analysis_plan", "time_zero")
TZ_LEVEL = {"same": "correct", "acceptable alternative": "correct", "different": "wrong",
            "missing": "missing"}
SEED = 20261216


def hrs(d) -> float | None:
    if d is None:
        return None
    if isinstance(d, dict):
        a, u = d.get("amount"), d.get("unit")
    else:
        a, u = d.amount, d.unit
    return None if a is None or u is None else round(a * HOURS[u], 3)


def nt(s) -> str | None:
    return sc.norm_text(s) or None


def eligibility(p, gold_crit, syn) -> tuple[str, str]:
    by = {c.id: c for c in p.eligibility}
    ok = sum(1 for g in gold_crit if (c := by.get(g.id)) is not None
             and sg.keys(c, syn, "strict") == sg.keys(g, syn, "strict")
             and len(c.atoms) == len(g.atoms))
    share = ok / len(gold_crit)
    lvl = "correct" if share >= 0.9 else "partly" if share >= 0.5 else "wrong"
    return lvl, f"{ok}/{len(gold_crit)} criteria right"


def eligibility_relaxed(p, gold_crit, syn) -> tuple[str, str]:
    """Exploratory (item 45, added after the results were seen): names and domains only."""
    by = {c.id: c for c in p.eligibility}
    ok = sum(1 for g in gold_crit if (c := by.get(g.id)) is not None
             and sg.keys(c, syn, "relaxed") == sg.keys(g, syn, "relaxed"))
    share = ok / len(gold_crit)
    lvl = "correct" if share >= 0.9 else "partly" if share >= 0.5 else "wrong"
    return lvl, f"{ok}/{len(gold_crit)} criteria right"


def arms(p, g, syn) -> tuple[str, str]:
    if not p.treatment_strategies:
        return "missing", "no arms"
    ga = {str(a["label"]): a for a in g["treatment_strategies"]}
    pa = {a.label: a for a in p.treatment_strategies}
    if set(ga) != set(pa):
        return "wrong", f"arms {sorted(pa)} vs gold {sorted(ga)}"
    if any(pa[k].is_comparator != ga[k]["is_comparator"] for k in ga):
        return "wrong", "comparator flag differs"
    diffs = []
    for k, a in ga.items():
        left = list(pa[k].components)
        for gc in a["components"]:
            name = sc.norm_name(gc["concept"]["name"], syn)
            i = next((i for i, c in enumerate(left)
                      if sc.norm_name(c.concept.name, syn) == name), None)
            if i is None:
                diffs.append(f"{k}: {gc['concept']['name']} not found")
                continue
            c = left.pop(i)
            for f, a_, b_ in (("dose", nt(c.dose), nt(gc.get("dose"))),
                              ("frequency", nt(c.frequency), nt(gc.get("frequency"))),
                              ("duration", hrs(c.duration), hrs(gc.get("duration"))),
                              ("end event", nt(c.end_event), nt(gc.get("end_event")))):
                if a_ != b_:
                    diffs.append(f"{k} {gc['concept']['name']}: {f}")
        diffs += [f"{k}: extra {c.concept.name}" for c in left]
    return ("correct", "all exact") if not diffs else ("partly", "; ".join(diffs[:4]))


def primary(p):
    return next((o for o in p.outcomes if o.primary), None)


def follow_up(p, g) -> tuple[str, str]:
    fu = p.follow_up
    if fu is None or fu.horizon is None:
        return "missing", "no horizon"
    gf = g["follow_up"]
    why = []
    if hrs(fu.horizon) != hrs(gf.get("horizon")):
        why.append(f"horizon {hrs(fu.horizon)} h vs {hrs(gf.get('horizon'))} h")
    if nt(fu.end_event) != nt(gf.get("end_event")):
        why.append("end event")
    if fu.end_rule != gf.get("end_rule"):
        why.append("end rule")
    name = sc.norm_text(g["primary_outcome"]["name"])
    if ("mortality" in name or "death" in name) and any(
            "death" in sc.norm_text(e) for e in fu.censoring_events):
        why.append("death censored")
    return ("correct", "") if not why else ("wrong", "; ".join(why))


def outcome(p, g) -> tuple[str, str]:
    o = primary(p)
    if o is None:
        return "missing", "no primary outcome"
    go = g["primary_outcome"]
    if not (sc.norm_text(o.name) == sc.norm_text(go["name"]) or lenient(o.name, go["name"])):
        return "wrong", f"{o.name[:50]!r}"
    h = o.horizon or p.follow_up.horizon
    why = []
    if hrs(h) != hrs(go.get("horizon")):
        why.append(f"horizon {hrs(h)} h vs {hrs(go.get('horizon'))} h")
    if nt(o.end_event or p.follow_up.end_event) != nt(go.get("end_event")):
        why.append("end event")
    return ("correct", "") if not why else ("partly", "; ".join(why))


def contrast(p, g) -> tuple[str, str]:
    gc = g["causal_contrast"]
    v, o = p.causal_contrast, str(getattr(p.causal_contrast_origin, "value",
                                          p.causal_contrast_origin))
    if v != gc["value"]:
        return "wrong", f"{v} vs {gc['value']}"
    return ("correct", "") if o == gc["origin"] else ("partly", f"origin {o} vs {gc['origin']}")


def origin_default(x) -> tuple[str, str]:
    o = str(getattr(x.origin, "value", x.origin))
    return ("correct", "") if o == "default" else ("wrong", f"origin {o}")


def fleiss(rows: list[list[str]]) -> float | None:
    """Fleiss' kappa: rows are subjects, each a list of the raters' categories."""
    n = len(rows[0]) if rows else 0
    if n < 2:
        return None
    cats = sorted({c for r in rows for c in r})
    p_j = [sum(r.count(c) for r in rows) / (len(rows) * n) for c in cats]
    p_i = [(sum(r.count(c) ** 2 for c in cats) - n) / (n * (n - 1)) for r in rows]
    pbar, pe = sum(p_i) / len(p_i), sum(x * x for x in p_j)
    return None if pe == 1 else (pbar - pe) / (1 - pe)


def tz_sheet(drafts: dict, golds: dict) -> int:
    xlsx, keyf = GOLD / "time_zero_rating.xlsx", GOLD / "time_zero_rating_key.json"
    if xlsx.exists():
        print(f"{xlsx.name} exists; not rebuilt (it may hold ratings)")
        return 0
    rows: dict[tuple, list] = {}
    for arm, ps in drafts.items():
        for nct, p in ps.items():
            a = p.time_zero.anchor_event if p.time_zero else "(none)"
            rows.setdefault((nct, a), []).append(arm)
    keys = sorted(rows)
    random.Random(SEED).shuffle(keys)
    wb = Workbook()
    ins = wb.active
    ins.title = "Instructions"
    for i, t in enumerate([
        "Time zero rating (SCORING part C, item 45). Each row is a drafted time zero for one "
        "trial, with the gold anchor and its acceptable alternatives. Model names are hidden.",
        "Rate: 'same' (the same event as the gold anchor), 'acceptable alternative' (an event in "
        "the gold's list, or one that gives the same start for both arms), 'different', or "
        "'missing' (no time zero).",
        "Two raters fill this independently; do not open the key or any model output.",
    ], 1):
        c = ins.cell(row=i, column=1, value=t)
        c.alignment = Alignment(wrap_text=True)
        c.font = Font(name="Arial", size=10)
    ins.column_dimensions["A"].width = 110
    ws = wb.create_sheet("Rate")
    hdr = [("Row", 6), ("Trial", 13), ("Gold anchor", 30), ("Acceptable alternatives", 40),
           ("Drafted time zero", 60), ("Rating", 22), ("Note", 30)]
    for j, (h, w) in enumerate(hdr, 1):
        c = ws.cell(row=1, column=j, value=h)
        c.font = Font(name="Arial", bold=True)
        c.fill = PatternFill("solid", fgColor="D9E1F2")
        ws.column_dimensions[c.column_letter].width = w
    dv = DataValidation(type="list", formula1='"same,acceptable alternative,different,missing"',
                        allow_blank=True)
    ws.add_data_validation(dv)
    key = {}
    for i, (nct, a) in enumerate(keys, 1):
        g = golds[nct]["time_zero"]
        vals = [i, sg.NAMES.get(nct, nct), g["anchor_event"],
                "; ".join(g.get("acceptable_alternatives") or []) or "(none)", a]
        for j, v in enumerate(vals, 1):
            c = ws.cell(row=i + 1, column=j, value=v)
            c.alignment = Alignment(wrap_text=True, vertical="top")
            c.font = Font(name="Arial", size=10)
        for j in (6, 7):
            ws.cell(row=i + 1, column=j).fill = PatternFill("solid", fgColor="FFF2CC")
        dv.add(ws.cell(row=i + 1, column=6).coordinate)
        key[str(i)] = {"nct": nct, "anchor": a, "arms": rows[(nct, a)]}
    wb.save(xlsx)
    keyf.write_text(json.dumps({"seed": SEED, "rows": key}, indent=2, ensure_ascii=False) + "\n",
                    "utf-8")
    return len(keys)


def main(argv: list[str]) -> int:
    run = Path(argv[0])
    out = Path(argv[argv.index("--out") + 1]) if "--out" in argv else ROOT / "eval" / "results"
    syn = sc.load_synonyms()
    golds = {json.loads(p.read_text("utf-8"))["nct_id"]: json.loads(p.read_text("utf-8"))
             for p in sorted(GOLD.glob("NCT*.gold.json"))}
    gcrit = sg.load_gold()
    ncts = sorted(golds)
    drafts = {a: sc.load_protocols(run / a / "rep1") for a in sg.PRIMARY_ARMS + sg.EXPLORATORY
              if (run / a / "rep1").exists()}
    tzf = GOLD / "time_zero_adjudicated.json"
    tz = json.loads(tzf.read_text("utf-8"))["rows"] if tzf.exists() else {}
    tz_by = {(v["nct"], arm): v["final"] for v in tz.values() for arm in v["arms"]}
    res: dict = {"run": run.name, "arms": {}}
    for arm, ps in drafts.items():
        per = {}
        for n in ncts:
            p, g = ps.get(n), golds[n]
            if p is None:
                per[n] = {e: ["missing", "no protocol"] for e in ELEMENTS}
                continue
            per[n] = {"eligibility": eligibility(p, gcrit[n], syn),
                      "eligibility_relaxed": eligibility_relaxed(p, gcrit[n], syn),
                      "treatment_strategies": arms(p, g, syn),
                      "follow_up": follow_up(p, g), "outcomes": outcome(p, g),
                      "causal_contrast": contrast(p, g),
                      "assignment": origin_default(p.assignment),
                      "analysis_plan": origin_default(p.analysis_plan),
                      "time_zero": (TZ_LEVEL[tz_by[(n, arm)]], tz_by[(n, arm)])
                      if (n, arm) in tz_by else ("missing", "not rated")}
        res["arms"][arm] = {"per_trial": per, "counts": {
            e: dict(Counter(per[n][e][0] for n in ncts)) for e in ELEMENTS}}
    res["fleiss_kappa"] = {e: fleiss([[res["arms"][a]["per_trial"][n][e][0]
                                       for a in sg.PRIMARY_ARMS if a in res["arms"]]
                                      for n in ncts]) for e in ELEMENTS}
    res["time_zero"] = ("two raters, adjudicated by rule (item 45); same or acceptable alternative "
                        "= correct" if tz else "not yet rated")
    n_tz = tz_sheet(drafts, golds)
    out.mkdir(parents=True, exist_ok=True)
    (out / f"partC_{run.name}.json").write_text(json.dumps(res, indent=2) + "\n", "utf-8")
    L = [f"# Part C: drafted TTE elements against the gold ({run.name}, replicate 1)", "",
         "SCORING part C and item 45. Gold: two annotators, LLM first-pass adjudication with an "
         "investigator check (item 42). Time zero is rated, not scored automatically "
         f"({n_tz or 'existing'} rows in eval/gold/time_zero_rating.xlsx).", "",
         "## Correct per element (of 10 trials)", "",
         "| Element | " + " | ".join(sg.LABEL[a] for a in res["arms"]) + " | Fleiss κ (3 models) |",
         "|---|" + "---|" * (len(res["arms"]) + 1)]
    for e in ELEMENTS:
        k = res["fleiss_kappa"][e]
        L.append(f"| {e.replace('_', ' ')} | " + " | ".join(
            "{c}/10 ({d})".format(c=res["arms"][a]["counts"][e].get("correct", 0), d=", ".join(
                f"{lv} {res['arms'][a]['counts'][e][lv]}" for lv in LEVELS[1:]
                if res["arms"][a]["counts"][e].get(lv))) for a in res["arms"])
            + f" | {'–' if k is None else f'{k:.2f}'} |")
    L += ["", "## Per trial (qwen3:32b)", "", "| Trial | " + " | ".join(
        e.replace("_", " ") for e in ELEMENTS) + " |", "|---|" + "---|" * len(ELEMENTS)]
    q = res["arms"].get("qwen3_32b", {}).get("per_trial", {})
    for n in ncts:
        L.append(f"| {sg.NAMES.get(n, n)} | " + " | ".join(
            q[n][e][0] + (f": {q[n][e][1]}" if q[n][e][1] else "") for e in ELEMENTS) + " |")
    (out / f"partC_{run.name}.md").write_text("\n".join(L) + "\n", "utf-8")
    print("\n".join(L))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
