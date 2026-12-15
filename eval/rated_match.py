"""Rated concept matches for part B (SCORING item 44, exploratory).

    uv run python eval/rated_match.py build runs/exit-H100-final
    uv run python eval/rated_match.py score runs/exit-H100-final --file <rated.xlsx>

build: writes ``eval/gold/rated_match.xlsx`` (blinded, shuffled rows, no model names) and the
key ``eval/gold/rated_match_key.json`` (row -> arms). The rater never opens the key.
score: reads the rated workbook and writes ``eval/results/partB_rated_<run>.md`` and ``.json``.
"""

from __future__ import annotations

import json
import random
import sys
from collections import Counter
from pathlib import Path

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.worksheet.datavalidation import DataValidation

sys.path.insert(0, str(Path(__file__).parent))
import phase0_scoring as sc  # noqa: E402
import score_gold as sg  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
GOLD = ROOT / "eval" / "gold"
XLSX, KEY = GOLD / "rated_match.xlsx", GOLD / "rated_match_key.json"
SEED = 20261215
SAME, DIFFERS, NONE = "same, constraints right", "same concept, constraint differs", "no match"


def show(item: tuple) -> str:
    """item = (name, domain, value, time, raw value, raw time)."""
    name, dom, _, _, v, t = item
    s = f"{name} [{dom}]"
    if v:
        s += f"; value {v}"
    if t:
        s += f"; time {t}"
    return s


def raw(c, syn) -> list[tuple]:
    if c is None or "parse_failed" in (c.notes or ""):
        return []
    out = []
    for a in c.atoms:
        v = None
        if a.value:
            v = (a.value.text or "present") if a.value.comparator == "present" else " ".join(
                str(x) for x in (a.value.comparator, a.value.value,
                                 f"to {a.value.upper}" if a.value.upper is not None else None,
                                 a.value.unit) if x is not None)
        t = None
        if a.temporal:
            tw = a.temporal.window
            w = f" {tw.amount:g} {tw.unit}" if tw else ""
            t = f"{a.temporal.relation}{w} ({a.temporal.anchor})"
        for x in a.concepts:
            out.append((x.name, x.domain, sc.value_key(a.value), sc.temporal_key(a.temporal), v, t,
                        sc.norm_name(x.name, syn)))
    return out


def unmatched(p: list[tuple], g: list[tuple]) -> tuple[list, list]:
    """Strict exact matching (normalized name, domain, value, time), one-to-one."""
    def k(x):
        return (x[6], x[1], x[2], x[3])
    left = list(p)
    gu = []
    for y in g:
        i = next((i for i, x in enumerate(left) if k(x) == k(y)), None)
        if i is None:
            gu.append(y)
        else:
            del left[i]
    return left, gu


def rows_for(run: Path) -> tuple[dict, dict]:
    gold, syn = sg.load_gold(), sc.load_synonyms()
    rows: dict[str, dict] = {}
    key: dict[str, list] = {}
    for arm in sg.PRIMARY_ARMS + sg.EXPLORATORY:
        prots = sc.load_protocols(run / arm / "rep1")
        for nct, crit in gold.items():
            by = {c.id: c for c in prots[nct].eligibility} if nct in prots else {}
            for g in crit:
                pu, gu = unmatched(raw(by.get(g.id), syn), raw(g, syn))
                plist = [show(x[:6]) for x in pu]
                for j, y in enumerate(gu):
                    sig = json.dumps([nct, g.id, show(y[:6]), plist, sum(
                        1 for z in gu[:j] if show(z[:6]) == show(y[:6]))])
                    rows.setdefault(sig, {"nct": nct, "cid": g.id, "text": g.text,
                                          "gold": show(y[:6]), "model": plist})
                    key.setdefault(sig, []).append(arm)
    return rows, key


def build(run: Path) -> None:
    if XLSX.exists():
        raise SystemExit(f"{XLSX} exists; it may hold ratings. Move it first.")
    rows, key = rows_for(run)
    sigs = sorted(rows)
    random.Random(SEED).shuffle(sigs)
    wb = Workbook()
    ins = wb.active
    ins.title = "Instructions"
    for i, t in enumerate([
        "Rated concept matches (SCORING item 44)",
        "Each row is one gold concept that a drafting model did not match exactly. Next to it "
        "are the model's concepts for the same criterion that also did not match exactly, "
        "numbered. The model's name is hidden; rows are shuffled.",
        "1. In 'Match #', write the number of the model concept that means the same thing as "
        "the gold concept, or leave it empty if none does. Use each number at most once among "
        "rows of the same trial and criterion with the same model list.",
        "2. In 'Rating', choose: 'same, constraints right' (same concept, and its value and "
        "time are right in meaning); 'same concept, constraint differs' (same concept, but the "
        "value or time is wrong or missing); 'no match'.",
        "Judge meaning, not wording: 'corticosteroids' and 'corticosteroid' are the same; "
        "'history of stroke' and 'stroke' are the same if the criterion is about past stroke. "
        "A broader or narrower concept is 'no match' unless it selects the same patients.",
        "Do not open eval/gold/rated_match_key.json or any model output while rating.",
        "Example row (green, row 2 of Rate): fill your own from row 3.",
    ], 1):
        c = ins.cell(row=i, column=1, value=t)
        c.font = Font(name="Arial", size=10, bold=i == 1)
        c.alignment = Alignment(wrap_text=True)
    ins.column_dimensions["A"].width = 110
    who = wb.create_sheet("Rater")
    for i, t in enumerate(["Name", "Role", "Date"], 1):
        who.cell(row=i, column=1, value=t).font = Font(name="Arial", bold=True)
        who.cell(row=i, column=2).fill = PatternFill("solid", fgColor="FFF2CC")
    who.column_dimensions["B"].width = 40
    ws = wb.create_sheet("Rate")
    hdr = [("Row", 6), ("Trial", 13), ("Criterion", 9), ("Criterion text", 50),
           ("Gold concept", 40), ("Model's unmatched concepts", 60), ("Match #", 9),
           ("Rating", 28), ("Note", 30)]
    for j, (h, w) in enumerate(hdr, 1):
        c = ws.cell(row=1, column=j, value=h)
        c.font = Font(name="Arial", bold=True)
        c.fill = PatternFill("solid", fgColor="D9E1F2")
        ws.column_dimensions[c.column_letter].width = w
    ex = ["ex", "NCT00000000", "E1", "Chronic steroid use", "corticosteroid [Drug]",
          "1. corticosteroids [Drug]\n2. chronic disease [Condition]", 1, SAME,
          "Plural only"]
    for j, v in enumerate(ex, 1):
        c = ws.cell(row=2, column=j, value=v)
        c.fill = PatternFill("solid", fgColor="E2EFDA")
        c.font = Font(name="Arial", size=10, italic=True)
        c.alignment = Alignment(wrap_text=True, vertical="top")
    dv = DataValidation(type="list", formula1=f'"{SAME},{DIFFERS},{NONE}"', allow_blank=True)
    ws.add_data_validation(dv)
    out_key = {}
    for i, sig in enumerate(sigs, 1):
        r = rows[sig]
        model = "\n".join(f"{n}. {m}" for n, m in enumerate(r["model"], 1)) or "(none)"
        vals = [i, sg.NAMES.get(r["nct"], r["nct"]), r["cid"], r["text"], r["gold"], model]
        for j, v in enumerate(vals, 1):
            c = ws.cell(row=i + 2, column=j, value=v)
            c.font = Font(name="Arial", size=10)
            c.alignment = Alignment(wrap_text=True, vertical="top")
        for j in (7, 8, 9):
            ws.cell(row=i + 2, column=j).fill = PatternFill("solid", fgColor="FFF2CC")
        dv.add(ws.cell(row=i + 2, column=8).coordinate)
        out_key[str(i)] = {"arms": key[sig], "nct": r["nct"], "cid": r["cid"],
                           "gold": r["gold"], "model": r["model"]}
    ws.freeze_panes = "A3"
    wb.save(XLSX)
    KEY.write_text(json.dumps({"seed": SEED, "run": run.name, "rows": out_key}, indent=2,
                              ensure_ascii=False) + "\n", "utf-8")
    n_arm = Counter(a for v in out_key.values() for a in v["arms"])
    print(f"{len(sigs)} rows -> {XLSX.name}; per arm: {dict(n_arm)}")


def score(run: Path, xlsx: Path) -> None:
    key = json.loads(KEY.read_text("utf-8"))["rows"]
    ws = load_workbook(xlsx, data_only=True)["Rate"]
    rated, problems = {}, []
    for r in ws.iter_rows(min_row=3, values_only=True):
        if r[0] is None:
            continue
        rid, num, rating = str(r[0]), r[6], (r[7] or "").strip()
        if len(r) > 9 and (r[9] or "").strip().lower() not in ("confirm", "change"):
            problems.append(f"row {rid}: investigator check '{r[9] or 'empty'}'")
        elif len(r) > 12 and (r[9] or "").strip().lower() == "confirm" and (
                r[6] != r[11] or (r[7] or "").strip() != (r[12] or "").strip()):
            problems.append(f"row {rid}: 'confirm' but Match # or Rating changed")
        if rating not in (SAME, DIFFERS, NONE):
            problems.append(f"row {rid}: rating '{rating or 'empty'}'")
        elif rating != NONE and not num:
            problems.append(f"row {rid}: '{rating}' without a match number")
        rated[rid] = (int(num) if num else None, rating)
    used: dict[tuple, set] = {}
    for rid, (num, rating) in rated.items():
        if num and rating != NONE:
            for arm in key[rid]["arms"]:
                k = (arm, key[rid]["nct"], key[rid]["cid"])
                if num in used.setdefault(k, set()):
                    problems.append(f"row {rid}: model concept {num} used twice for {k}")
                used[k].add(num)
    if problems:
        raise SystemExit("Not scored:\n" + "\n".join(f"- {p}" for p in problems))
    gold, syn = sg.load_gold(), sc.load_synonyms()
    add: dict[tuple, Counter] = {}
    for rid, (_, rating) in rated.items():
        for arm in key[rid]["arms"]:
            add.setdefault((arm, key[rid]["nct"], key[rid]["cid"]), Counter())[rating] += 1
    res = {"run": run.name, "rated_file": xlsx.name, "arms": {}}
    for arm in sg.PRIMARY_ARMS + sg.EXPLORATORY:
        prots = sc.load_protocols(run / arm / "rep1")
        tot = {m: sc.PRF() for m in ("strict", "relaxed", "rated_strict", "rated_relaxed")}
        for nct, crit in gold.items():
            by = {c.id: c for c in prots[nct].eligibility} if nct in prots else {}
            for g in crit:
                p = by.get(g.id)
                s, rl = sc.PRF(), sc.PRF()
                s.add(sg.keys(p, syn, "strict"), sg.keys(g, syn, "strict"))
                rl.add(sg.keys(p, syn, "relaxed"), sg.keys(g, syn, "relaxed"))
                a = add.get((arm, nct, g.id), Counter())
                tot["strict"] += s
                tot["relaxed"] += rl
                tot["rated_strict"] += sc.PRF(s.tp + a[SAME], s.pred, s.ref)
                tot["rated_relaxed"] += sc.PRF(max(rl.tp, s.tp + a[SAME] + a[DIFFERS]),
                                               s.pred, s.ref)
        res["arms"][arm] = {m: {"tp": x.tp, "pred": x.pred, "gold": x.ref,
                                "precision": x.precision, "recall": x.recall, "f1": x.f1}
                            for m, x in tot.items()}
    out = ROOT / "eval" / "results"
    (out / f"partB_rated_{run.name}.json").write_text(json.dumps(res, indent=2) + "\n", "utf-8")
    L = [f"# Part B, rated matches ({run.name}, replicate 1; SCORING item 44, exploratory)", "",
         "Exact scores are the pre-registered result (item 43). Rated scores add the concepts "
         "a rater judged the same in meaning. Added after the exact results were seen.", "",
         "| Arm | Score | Precision | Recall | F1 | TP / pred / gold |",
         "|---|---|---|---|---|---|"]
    for arm, a in res["arms"].items():
        for m in ("strict", "rated_strict", "relaxed", "rated_relaxed"):
            x = a[m]
            L.append(f"| {sg.LABEL[arm]} | {m.replace('_', ' ')} | {sg.pct(x['precision'])} | "
                     f"{sg.pct(x['recall'])} | {sg.pct(x['f1'])} | "
                     f"{x['tp']} / {x['pred']} / {x['gold']} |")
    (out / f"partB_rated_{run.name}.md").write_text("\n".join(L) + "\n", "utf-8")
    print("\n".join(L))


def main(argv: list[str]) -> int:
    cmd, run = argv[0], Path(argv[1])
    if cmd == "build":
        build(run)
    else:
        score(run, Path(argv[argv.index("--file") + 1]) if "--file" in argv else XLSX)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
