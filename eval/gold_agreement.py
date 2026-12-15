"""Gold annotation: agreement of the two annotators before adjudication (eval/gold/README.md:
"Report Cohen's kappa on concept presence plus domain before adjudication"), and the
adjudication workbook.

    uv run python eval/gold_agreement.py --a HR --b AQ

Reads ``eval/gold/<NCT>.<a>.json`` and ``<NCT>.<b>.json`` and writes:
- ``eval/results/gold_agreement.md``: agreement per trial and overall;
- ``eval/gold/adjudication.xlsx``: every disagreement side by side, for the adjudicator
  (never overwritten once it holds a decision).

Concepts are matched one-to-one within a criterion by normalized name (Phase 0 part B, with
the adjudicated ``synonyms.json``); a *lenient* name match (as in compare_references.py,
exploratory, not pre-registered) is reported beside it. Each concept either annotator gave is
one item, labelled by each annotator with its domain or "absent"; kappa is computed over these
items. *Strict* agreement adds the atom's value and time constraint, among matched concepts.
Time zero is free text: never scored, always sent to adjudication.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
EVAL = ROOT / "eval"
GOLD = EVAL / "gold"
sys.path.insert(0, str(EVAL))

from compare_references import kappa, lenient  # noqa: E402
from phase0_scoring import load_synonyms, norm_name, norm_text  # noqa: E402

HOURS = {"minute": 1 / 60, "hour": 1, "day": 24, "week": 168, "month": 730.5, "year": 8766}
NAMES = {"NCT03872011": "Lyu et al."}


def hours(d: dict | None) -> float | None:
    if not d or d.get("amount") is None or d.get("unit") not in HOURS:
        return None
    return round(d["amount"] * HOURS[d["unit"]], 3)


def concepts(c: dict) -> list[dict]:
    """A criterion's concepts, each with its atom's value and time constraint."""
    out = []
    for a in c.get("atoms") or []:
        v, t = a.get("value") or {}, a.get("temporal") or {}
        vkey = (v.get("comparator"), v.get("value"), v.get("upper"),
                norm_text(v.get("unit")) or None) if v else None
        tkey = (t.get("relation"), hours(t.get("window")),
                norm_text(t.get("anchor")) or None) if t else None
        for x in a.get("concepts") or []:
            out.append({"name": x["name"], "domain": x.get("domain"), "strict": (vkey, tkey),
                        "negated": bool(a.get("negated"))})
    return out


def match(xs: list[dict], ys: list[dict], syn: dict, loose: bool) -> list[tuple]:
    """One-to-one pairs (x, y), x or y None when unmatched: exact names first, then lenient."""
    left, pairs = list(ys), []
    rest = []
    for x in xs:
        i = next((i for i, y in enumerate(left)
                  if norm_name(x["name"], syn) == norm_name(y["name"], syn)), None)
        if i is None:
            rest.append(x)
        else:
            pairs.append((x, left.pop(i)))
    for x in rest:
        i = next((i for i, y in enumerate(left) if loose and lenient(x["name"], y["name"])), None)
        pairs.append((x, left.pop(i) if i is not None else None))
    pairs += [(None, y) for y in left]
    return pairs


def atom_text(c: dict) -> str:
    parts = []
    for a in c.get("atoms") or []:
        names = f" {a.get('concept_logic', 'any')} ".join(
            f"{x['name']} [{x.get('domain')}]" for x in a.get("concepts") or [])
        v, t = a.get("value"), a.get("temporal")
        s = ("NOT " if a.get("negated") else "") + names
        if v:
            s += f" {v.get('comparator')} {v.get('value') if v.get('value') is not None else ''}"
            s += f"–{v['upper']}" if v.get("upper") is not None else ""
            s += f" {v.get('unit') or ''}".rstrip()
        if t:
            w = t.get("window") or {}
            s += (f"; {t.get('relation')} {w.get('amount', '')} {w.get('unit', '')} "
                  f"{t.get('anchor')}").replace("  ", " ")
        parts.append(s.strip())
    logic = f" {(c.get('atom_logic') or 'all').upper()} "
    return logic.join(parts) or "(no concept)"


def compare(a: dict, b: dict, syn: dict, la: str, lb: str) -> dict:
    nct = a["nct_id"]
    r = {"nct_id": nct, "items": [], "items_lenient": [], "strict": [0, 0], "cats": [],
         "complexity": [], "dis": [], "n": [0, 0]}
    cb = {c["id"]: c for c in b["criteria"]}
    for ca in a["criteria"]:
        cbb = cb.get(ca["id"], {})
        xa, xb = concepts(ca), concepts(cbb)
        r["n"][0] += len(xa)
        r["n"][1] += len(xb)
        exact = match(xa, xb, syn, loose=False)
        for x, y in exact:
            r["items"].append((x["domain"] if x else "absent", y["domain"] if y else "absent"))
        loose = match(xa, xb, syn, loose=True)
        for x, y in loose:
            r["items_lenient"].append((x["domain"] if x else "absent",
                                       y["domain"] if y else "absent"))
        both = [(x, y) for x, y in exact if x and y]
        r["strict"][0] += sum(x["strict"] == y["strict"] and x["negated"] == y["negated"]
                              for x, y in both)
        r["strict"][1] += len(both)
        r["cats"].append((ca.get("category"), cbb.get("category")))
        r["complexity"].append((ca.get("complexity"), cbb.get("complexity")))
        same = (all(x and y and x["domain"] == y["domain"] and x["strict"] == y["strict"]
                    and x["negated"] == y["negated"] for x, y in exact)
                and ca.get("atom_logic") == cbb.get("atom_logic")
                and ca.get("category") == cbb.get("category"))
        if not same:
            r["dis"].append({"element": "criterion", "item": ca["id"], "text": ca["text"],
                             la: atom_text(ca) + f" | {ca.get('category')}",
                             lb: atom_text(cbb) + f" | {cbb.get('category')}"})
    ab = {s["label"]: s for s in b["treatment_strategies"]}
    for s in a["treatment_strategies"]:
        t = ab.get(s["label"], {})
        va = (s.get("is_comparator"), sorted(norm_text(c["concept"]["name"])
                                             for c in s.get("components") or []))
        vb = (t.get("is_comparator"), sorted(norm_text(c["concept"]["name"])
                                             for c in t.get("components") or []))
        if va != vb:
            def arm(x):
                comps = "; ".join(c["concept"]["name"] for c in x.get("components") or [])
                return f"comparator={x.get('is_comparator')}; {comps or '(no component)'}"
            r["dis"].append({"element": "arm", "item": s["label"],
                             "text": s.get("description") or "", la: arm(s), lb: arm(t)})
    for el, fa, fb in (
            ("time zero", a["time_zero"], b["time_zero"]),
            ("follow-up", a["follow_up"], b["follow_up"]),
            ("primary outcome", {k: a["primary_outcome"].get(k) for k in ("horizon", "end_event")},
             {k: b["primary_outcome"].get(k) for k in ("horizon", "end_event")}),
            ("causal contrast", {k: a["causal_contrast"].get(k) for k in ("value", "origin")},
             {k: b["causal_contrast"].get(k) for k in ("value", "origin")})):
        def key(d):
            return json.dumps({k: (hours(v) if isinstance(v, dict) and "unit" in v
                                   else norm_text(v) if isinstance(v, str) else v)
                               for k, v in d.items()}, sort_keys=True)
        if el == "time zero" or key(fa) != key(fb):
            r["dis"].append({"element": el, "item": "", "text": "",
                             la: json.dumps(fa, ensure_ascii=False),
                             lb: json.dumps(fb, ensure_ascii=False)})
    return r


def pct(x, n):
    return f"{x}/{n} ({100 * x / n:.0f}%)" if n else "–"


def k(pairs):
    v = kappa(pairs)
    return "–" if v is None else f"{v:.2f}"


def render(rows: list[dict], la: str, lb: str) -> str:
    allit = [p for r in rows for p in r["items"]]
    allle = [p for r in rows for p in r["items_lenient"]]
    st = [sum(r["strict"][i] for r in rows) for i in (0, 1)]
    na, nb = (sum(r["n"][i] for r in rows) for i in (0, 1))
    both = sum(x != "absent" and y != "absent" for x, y in allit)
    lines = [
        f"# Gold annotation: agreement before adjudication ({la} vs {lb})", "",
        "Written by `eval/gold_agreement.py`. Concept presence plus domain: each concept either "
        "annotator gave is an item labelled with its domain or *absent*; kappa over the items. "
        "Lenient names are exploratory.", "",
        "| | Overall |", "|---|---|",
        f"| Concepts ({la} / {lb}) | {na} / {nb} |",
        f"| Matched by name (exact) | {both}; Dice {2 * both / (na + nb):.2f} |",
        f"| Kappa, presence + domain (exact names) | {k(allit)} ({len(allit)} items) |",
        f"| Kappa, presence + domain (lenient names) | {k(allle)} ({len(allle)} items) |",
        f"| Strict (value and time equal, among matched) | {pct(*st)} |",
        f"| Criterion category kappa | {k([p for r in rows for p in r['cats']])} |",
        f"| Criterion complexity kappa | {k([p for r in rows for p in r['complexity']])} |",
        f"| Disagreements for adjudication | {sum(len(r['dis']) for r in rows)} |", "",
        "| Trial | Concepts | Kappa (exact) | Kappa (lenient) | Strict | To adjudicate |",
        "|---|---|---|---|---|---|"]
    for r in rows:
        name = NAMES.get(r["nct_id"], r["nct_id"])
        lines.append(f"| {name} | {r['n'][0]} / {r['n'][1]} | {k(r['items'])} | "
                     f"{k(r['items_lenient'])} | {pct(*r['strict'])} | {len(r['dis'])} |")
    return "\n".join(lines) + "\n"


def workbook(items: list[dict], la: str, lb: str, path: Path) -> None:
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.worksheet.datavalidation import DataValidation

    wb = Workbook()
    ins = wb.active
    ins.title = "Instructions"
    ins.column_dimensions["A"].width = 120
    for i, t in enumerate([
            "Adjudication of the gold annotation", "",
            f"Each row is one item where annotators {la} and {lb} differ. Read the registry text "
            "(the Criteria and Elements sheets of the annotators' workbooks hold it too), then "
            f"choose {la}, {lb}, or 'edit' in Decision. For 'edit', write the correct version in "
            "'Corrected version' in the same form. Give a one-line reason for every row.",
            "Time zero is always listed: rate each annotator's anchor and write the final anchor "
            "and acceptable alternatives.",
            "Do not open any model output (runs/, eval/results/) while adjudicating."], 1):
        c = ins.cell(row=i, column=1, value=t)
        c.font = Font(name="Arial", bold=i == 1, size=12 if i == 1 else 10)
        c.alignment = Alignment(wrap_text=True)
    who = wb.create_sheet("Adjudicator")
    for i, f in enumerate(("Name", "Role", "Date"), 1):
        who.cell(row=i, column=1, value=f).font = Font(name="Arial", bold=True)
        who.cell(row=i, column=2).fill = PatternFill("solid", fgColor="FFF2CC")
    who.column_dimensions["B"].width = 36
    ws = wb.create_sheet("Disagreements")
    cols = [("ID", 5), ("Trial", 13), ("Element", 13), ("Item", 7), ("Registry text", 45),
            (la, 45), (lb, 45), ("Decision", 10), ("Corrected version", 40), ("Reason", 30)]
    for j, (h, w) in enumerate(cols, 1):
        c = ws.cell(row=1, column=j, value=h)
        c.font = Font(name="Arial", bold=True)
        c.fill = PatternFill("solid", fgColor="D9E1F2")
        ws.column_dimensions[c.column_letter].width = w
    dv = DataValidation(type="list", formula1=f'"{la},{lb},edit"', allow_blank=True)
    ws.add_data_validation(dv)
    for i, x in enumerate(items, 2):
        vals = [x["id"], NAMES.get(x["nct_id"], x["nct_id"]), x["element"], x["item"],
                x["text"], x[la], x[lb]]
        for j, v in enumerate(vals, 1):
            c = ws.cell(row=i, column=j, value=v)
            c.font = Font(name="Arial", size=10)
            c.alignment = Alignment(wrap_text=True, vertical="top")
        for j in (8, 9, 10):
            ws.cell(row=i, column=j).fill = PatternFill("solid", fgColor="FFF2CC")
        dv.add(ws.cell(row=i, column=8).coordinate)
    ws.freeze_panes = "F2"
    wb.active = wb.index(ins)
    wb.save(path)


def main(argv: list[str]) -> int:
    la = argv[argv.index("--a") + 1] if "--a" in argv else "HR"
    lb = argv[argv.index("--b") + 1] if "--b" in argv else "AQ"
    syn = load_synonyms()
    rows = []
    for fa in sorted(GOLD.glob(f"NCT*.{la}.json")):
        fb = fa.with_name(fa.name.replace(f".{la}.", f".{lb}."))
        if not fb.exists():
            print(f"missing {fb.name}")
            return 1
        a, b = (json.loads(f.read_text(encoding="utf-8")) for f in (fa, fb))
        rows.append(compare(a, b, syn, la, lb))
    items = [{**d, "nct_id": r["nct_id"]} for r in rows for d in r["dis"]]
    for i, x in enumerate(items, 1):
        x["id"] = i
    md = render(rows, la, lb)
    (EVAL / "results").mkdir(exist_ok=True)
    (EVAL / "results" / "gold_agreement.md").write_text(md, encoding="utf-8")
    adj = GOLD / "adjudication.xlsx"
    if adj.exists():
        from openpyxl import load_workbook
        if any(r[7] for r in load_workbook(adj)["Disagreements"].iter_rows(min_row=2,
                                                                           values_only=True)):
            print(f"{adj.name} already holds decisions: not overwritten")
            adj = None
    if adj is not None:
        workbook(items, la, lb, adj)
    sys.stdout.reconfigure(encoding="utf-8")
    print(md)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
