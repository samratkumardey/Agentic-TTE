"""Score part B (concept P/R/F1) of a Phase 0 run against the adjudicated gold (SCORING part B,
items 42 and 43).

    uv run python eval/score_gold.py runs/exit-H100-final [--out eval/results]

Reads replicate 1 of every arm, ``eval/gold/<NCT>.gold.json`` and ``eval/gold/synonyms.json``.
Writes ``<out>/partB_<run>.md`` and ``.json``. Registry-structured criteria are listed, not
scored (item 43).
"""

from __future__ import annotations

import json
import random
import sys
from collections import Counter
from itertools import combinations
from pathlib import Path

from scipy.stats import spearmanr

sys.path.insert(0, str(Path(__file__).parent))
import phase0_scoring as sc  # noqa: E402
from compare_references import kappa, lenient  # noqa: E402

from agentic_tte.protocol.models import Criterion  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
GOLD = ROOT / "eval" / "gold"
PRIMARY_ARMS = ("qwen3_32b", "alibayram_medgemma_27b", "gpt-oss_20b")  # pre-registered
EXPLORATORY = ("gpt-oss_20b-low",)  # amendment 3: reported apart
LABEL = {"qwen3_32b": "qwen3:32b", "alibayram_medgemma_27b": "medgemma:27b",
         "gpt-oss_20b": "gpt-oss:20b", "gpt-oss_20b-low": "gpt-oss:20b low"}
NAMES = {"NCT03872011": "Lyu et al."}
B, SEED = 2000, 20261024


def load_gold() -> dict[str, list[Criterion]]:
    out = {}
    for p in sorted(GOLD.glob("NCT*.gold.json")):
        g = json.loads(p.read_text("utf-8"))
        out[g["nct_id"]] = [Criterion.model_validate(
            {k: v for k, v in c.items() if k != "registry_error"}) for c in g["criteria"]]
    return out


def keys(c: Criterion | None, syn: dict, mode: str) -> Counter:
    """mode: relaxed, strict, value (relaxed + value) or time (relaxed + time)."""
    if c is None or "parse_failed" in (c.notes or ""):
        return Counter()
    out = Counter()
    for a in c.atoms:
        for x in a.concepts:
            k: tuple = (sc.norm_name(x.name, syn), x.domain)
            if mode in ("strict", "value"):
                k += (sc.value_key(a.value),)
            if mode in ("strict", "time"):
                k += (sc.temporal_key(a.temporal),)
            out[k] += 1
    return out


def items(c: Criterion | None, syn: dict) -> list[tuple]:
    if c is None or "parse_failed" in (c.notes or ""):
        return []
    return [(sc.norm_name(x.name, syn), x.domain, sc.value_key(a.value),
             sc.temporal_key(a.temporal))
            for a in c.atoms for x in a.concepts]


def lenient_prf(p: list[tuple], g: list[tuple], strict: bool) -> sc.PRF:
    """Exploratory: exact names first, then lenient names (compare_references.lenient), with
    equal domain (and, if strict, equal value and time); one-to-one, greedy."""
    left, tp = list(g), 0
    rest = []
    for x in p:
        i = next((i for i, y in enumerate(left) if x == y or (not strict and x[:2] == y[:2])),
                 None)
        if i is None:
            rest.append(x)
        else:
            tp += 1
            del left[i]
    for x in rest:
        i = next((i for i, y in enumerate(left) if x[1] == y[1] and lenient(x[0], y[0])
                  and (not strict or x[2:] == y[2:])), None)
        if i is not None:
            tp += 1
            del left[i]
    return sc.PRF(tp, len(p), len(g))


def score_trial(pred: list[Criterion] | None, gold: list[Criterion], syn: dict) -> dict:
    by_id = {c.id: c for c in (pred or []) if c.source != "registry_structured"}
    gold_ids = {c.id for c in gold}
    extra = sorted(set(by_id) - gold_ids)
    if extra:
        raise ValueError(f"criteria {extra} have no gold counterpart")
    t = {m: sc.PRF() for m in ("relaxed", "strict", "relaxed_lenient", "strict_lenient")}
    match = Counter()
    atoms_diff, cat, cx = [], [], []
    for g in gold:
        p = by_id.get(g.id)
        if p is not None and p.text != g.text:
            raise ValueError(f"criterion {g.id} does not align: {p.text[:40]!r}")
        for m in ("relaxed", "strict"):
            t[m].add(keys(p, syn, m), keys(g, syn, m))
            t[f"{m}_lenient"] += lenient_prf(items(p, syn), items(g, syn), m == "strict")
        for m in ("value", "time"):
            match[m] += sum((keys(p, syn, m) & keys(g, syn, m)).values())
        if p is not None:
            atoms_diff.append(abs(len(p.atoms) - len(g.atoms)))
            cat.append((p.category, g.category))
            if p.complexity and g.complexity:
                cx.append((p.complexity, g.complexity))
    return {**t, "value_ok": match["value"],
            "time_ok": match["time"], "atoms_diff": atoms_diff, "category": cat,
            "complexity": cx, "n_complex": sum(g.complexity == "complex" for g in gold),
            "structured": sorted(c.id for c in (pred or []) if c.source == "registry_structured"),
            "missing_trial": pred is None}


def pooled(trials: list[dict], m: str) -> sc.PRF:
    out = sc.PRF()
    for t in trials:
        out += t[m]
    return out


def boot(per: dict[str, list[dict]], ncts: list[str]) -> dict:
    """Cluster bootstrap over trials: percentile 95% intervals and paired F1 differences."""
    rng = random.Random(SEED)
    draws: dict[tuple, list[float]] = {}
    for _ in range(B):
        idx = [rng.randrange(len(ncts)) for _ in ncts]
        f1 = {}
        for arm, ts in per.items():
            for m in ("relaxed", "strict", "relaxed_lenient", "strict_lenient"):
                s = pooled([ts[i] for i in idx], m)
                for stat in ("precision", "recall", "f1"):
                    v = getattr(s, stat)
                    if v is not None:
                        draws.setdefault((arm, m, stat), []).append(v)
                f1[(arm, m)] = s.f1
        for a, b in combinations([a for a in per if a in PRIMARY_ARMS], 2):
            for m in ("relaxed", "strict"):
                if f1[(a, m)] is not None and f1[(b, m)] is not None:
                    draws.setdefault((f"{a}-{b}", m, "diff"), []).append(f1[(a, m)] - f1[(b, m)])

    def ci(xs: list[float]) -> list[float]:
        xs = sorted(xs)
        return [xs[int(0.025 * (len(xs) - 1))], xs[int(0.975 * (len(xs) - 1))]]
    return {"|".join(k): ci(v) for k, v in draws.items()}


def pct(x):
    return "–" if x is None else f"{100 * x:.1f}"


def main(argv: list[str]) -> int:
    run = Path(argv[0])
    out = Path(argv[argv.index("--out") + 1]) if "--out" in argv else ROOT / "eval" / "results"
    gold, syn = load_gold(), sc.load_synonyms()
    ncts = sorted(gold)
    per: dict[str, list[dict]] = {}
    for arm in PRIMARY_ARMS + EXPLORATORY:
        d = run / arm / "rep1"
        if not d.exists():
            continue
        prots = sc.load_protocols(d)
        per[arm] = [score_trial(prots[n].eligibility if n in prots else None, gold[n], syn)
                    for n in ncts]
    ci = boot(per, ncts)
    res = {"run": run.name, "replicate": 1, "gold": "eval/gold/<NCT>.gold.json (item 42)",
           "n_trials": len(ncts), "n_gold_criteria": sum(len(g) for g in gold.values()),
           "n_gold_concepts": sum(sum(len(a.concepts) for a in c.atoms)
                                  for g in gold.values() for c in g),
           "bootstrap": {"resamples": B, "seed": SEED}, "arms": {}}
    for arm, ts in per.items():
        r = {}
        for m in ("relaxed", "strict", "relaxed_lenient", "strict_lenient"):
            s = pooled(ts, m)
            r[m] = {"tp": s.tp, "pred": s.pred, "gold": s.ref, "precision": s.precision,
                    "recall": s.recall, "f1": s.f1,
                    "ci": {st: ci.get(f"{arm}|{m}|{st}") for st in ("precision", "recall", "f1")},
                    "macro": {st: sc.mean(getattr(t[m], st) for t in ts)
                              for st in ("precision", "recall", "f1")}}
        rel = pooled(ts, "relaxed").tp
        cats = [x for t in ts for x in t["category"]]
        cxs = [x for t in ts for x in t["complexity"]]
        errs = [t["strict"].pred + t["strict"].ref - 2 * t["strict"].tp for t in ts]
        rho = spearmanr([t["n_complex"] for t in ts], errs)
        r["secondary"] = {
            "value_accuracy": sum(t["value_ok"] for t in ts) / rel if rel else None,
            "time_accuracy": sum(t["time_ok"] for t in ts) / rel if rel else None,
            "atoms_abs_diff_mean": sc.mean(x for t in ts for x in t["atoms_diff"]),
            "category_accuracy": sum(a == b for a, b in cats) / len(cats) if cats else None,
            "complexity_kappa": kappa(cxs) if cxs else None,
            "spearman_complex_vs_errors": {"rho": float(rho.statistic), "p": float(rho.pvalue)},
            "trial_failures": sum(t["missing_trial"] for t in ts),
        }
        r["per_trial"] = {n: {"strict": [t["strict"].tp, t["strict"].pred, t["strict"].ref],
                              "relaxed": [t["relaxed"].tp, t["relaxed"].pred, t["relaxed"].ref],
                              "f1_strict": t["strict"].f1, "f1_relaxed": t["relaxed"].f1,
                              "n_complex": t["n_complex"], "strict_errors": e,
                              "structured_not_scored": t["structured"]}
                          for n, t, e in zip(ncts, ts, errs, strict=True)}
        res["arms"][arm] = r
    res["f1_differences"] = {k.rsplit("|", 2)[0] + " " + k.split("|")[1]: v
                             for k, v in ci.items() if k.endswith("|diff")}
    out.mkdir(parents=True, exist_ok=True)
    (out / f"partB_{run.name}.json").write_text(json.dumps(res, indent=2) + "\n", "utf-8")
    (out / f"partB_{run.name}.md").write_text(render(res, ncts), "utf-8")
    print((out / f"partB_{run.name}.md").read_text("utf-8"))
    return 0


def render(r: dict, ncts: list[str]) -> str:
    L = [f"# Part B: concept extraction against the gold ({r['run']}, replicate 1)", "",
         f"Gold: {r['n_trials']} trials, {r['n_gold_criteria']} free-text criteria, "
         f"{r['n_gold_concepts']} concepts; two annotators, disagreements adjudicated by an LLM "
         "first pass with an investigator check (SCORING items 42, 43). Registry-structured "
         "criteria (minimumAge) are listed, not scored. 95% intervals: cluster bootstrap over "
         f"trials ({r['bootstrap']['resamples']} resamples, seed {r['bootstrap']['seed']}).", "",
         "## Primary endpoint: strict micro-F1", "",
         "| Arm | Match | Precision | Recall | F1 (95% CI) | Macro F1 | TP / pred / gold |",
         "|---|---|---|---|---|---|---|"]
    for arm, a in r["arms"].items():
        for m in ("strict", "relaxed"):
            x = a[m]
            c = x["ci"]["f1"]
            cis = f" ({pct(c[0])}–{pct(c[1])})" if c else ""
            L.append(f"| {LABEL[arm]} | {m} | {pct(x['precision'])} | {pct(x['recall'])} | "
                     f"{pct(x['f1'])}{cis} | {pct(x['macro']['f1'])} | "
                     f"{x['tp']} / {x['pred']} / {x['gold']} |")
    L += ["", "gpt-oss:20b low is the exploratory arm (amendment 3), never in the comparison.", "",
          "## Exploratory: lenient names (item 43, added after the exact results were seen)", "",
          "Names match when equal, when one's words contain the other's (2+ words) or when spelled "
          "almost alike (as for the annotators' agreement). Domain, value and time as above. "
          "Not the pre-registered endpoint.", "",
          "| Arm | Match | Precision | Recall | F1 (95% CI) |", "|---|---|---|---|---|"]
    for arm, a in r["arms"].items():
        for m in ("strict_lenient", "relaxed_lenient"):
            x = a[m]
            c = x["ci"]["f1"]
            L.append(f"| {LABEL[arm]} | {m.split('_')[0]} | {pct(x['precision'])} | "
                     f"{pct(x['recall'])} | {pct(x['f1'])} ({pct(c[0])}–{pct(c[1])}) |")
    L += ["",
          "## F1 differences between the pre-registered models (paired bootstrap, 95% CI)", "",
          "| Pair | Match | Difference CI |", "|---|---|---|"]
    for k, v in r["f1_differences"].items():
        pair, m = k.rsplit(" ", 1)
        L.append(f"| {pair.replace('-alibayram', ' vs alibayram').replace('-gpt', ' vs gpt')} | "
                 f"{m} | {pct(v[0])} to {pct(v[1])} |")
    L += ["", "## Secondary measures", "",
          "| Arm | Value acc. | Time acc. | Atoms abs. diff | Category acc. | Complexity κ | "
          "Spearman ρ (p) | Trial failures |", "|---|---|---|---|---|---|---|---|"]
    for arm, a in r["arms"].items():
        s = a["secondary"]
        k = s["complexity_kappa"]
        L.append(f"| {LABEL[arm]} | {pct(s['value_accuracy'])} | {pct(s['time_accuracy'])} | "
                 f"{s['atoms_abs_diff_mean']:.2f} | {pct(s['category_accuracy'])} | "
                 f"{'–' if k is None else f'{k:.2f}'} | "
                 f"{s['spearman_complex_vs_errors']['rho']:.2f} "
                 f"({s['spearman_complex_vs_errors']['p']:.2f}) | {s['trial_failures']} |")
    L += ["", "## Per trial: strict F1", "",
          "| Trial | " + " | ".join(LABEL[a] for a in r["arms"]) + " |",
          "|---|" + "---|" * len(r["arms"])]
    for n in ncts:
        L.append(f"| {NAMES.get(n, n)} | " + " | ".join(
            pct(a["per_trial"][n]["f1_strict"]) for a in r["arms"].values()) + " |")
    return "\n".join(L) + "\n"


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
