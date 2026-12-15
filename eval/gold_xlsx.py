"""The gold annotation (SCORING.md parts B and C, eval/gold/README.md) as an Excel workbook.

    uv run python eval/gold_xlsx.py build [out.xlsx]          # blank workbook from templates/
    uv run python eval/gold_xlsx.py read <filled.xlsx>        # -> eval/gold/<NCT>.<initials>.json

The workbook holds only the registry text of each trial (public), never a model output. One
row per concept: rows with the same trial, criterion and atom number are one atom. ``read``
writes one file per trial in the template's own structure, which the scorer reads, plus the
annotator's synonyms as ``synonyms.<initials>.json`` (the adjudicated ``synonyms.json`` is
never overwritten).
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.worksheet.datavalidation import DataValidation

ROOT = Path(__file__).resolve().parent.parent
GOLD = ROOT / "eval" / "gold"
TEMPLATES = GOLD / "templates"
FONT = "Arial"
HEAD = PatternFill("solid", fgColor="D9E1F2")
INPUT = PatternFill("solid", fgColor="FFF2CC")
GIVEN = PatternFill("solid", fgColor="F2F2F2")
EXAMPLE_FILL = PatternFill("solid", fgColor="E2EFDA")
THIN = Side(style="thin", color="BFBFBF")
BOX = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)
ROWS_PER_CRITERION = 3
ROWS_PER_ARM = 3

LISTS = {
    "kind": "inclusion,exclusion",
    "logic": "all,any",
    "category": "clinical,administrative",
    "complexity": "simple,complex",
    "domain": "Demographic,Condition,Device,Procedure,Drug,Measurement,Observation,Visit",
    "yesno": "yes,no",
    "comparator": "<,<=,=,>=,>,between,present",
    "relation": "x_within_t_before_y,x_within_t_after_y,x_before_y,x_after_y,x_at_time_of_y,"
                "cumulative_duration",
    "unit": "minute,hour,day,week,month,year",
    "end_rule": "first,last",
    "contrast": "intention_to_treat,per_protocol",
    "origin": "registry,default",
}

# (heading, width, list name or None, given by us (grey) or filled by the annotator (yellow))
CRIT_COLS = [
    ("Trial", 13, None, True), ("Criterion", 9, None, True), ("Kind", 10, None, True),
    ("Registry text", 50, None, True),
    ("Atom #", 7, None, False), ("Concept name", 26, None, False),
    ("Domain", 13, "domain", False), ("Concepts in atom: all/any", 11, "logic", False),
    ("Negated", 8, "yesno", False),
    ("Value comparator", 11, "comparator", False), ("Value", 8, None, False),
    ("Upper (between)", 8, None, False), ("Unit", 10, None, False),
    ("Value wording", 18, None, False),
    ("Time relation", 20, "relation", False), ("Window amount", 8, None, False),
    ("Window unit", 9, "unit", False), ("Anchor", 16, None, False),
    ("Atoms in criterion: all/any", 11, "logic", False), ("Category", 12, "category", False),
    ("Complexity", 11, "complexity", False), ("Registry error", 22, None, False),
]
ARM_COLS = [
    ("Trial", 13, None, True), ("Arm", 10, None, True), ("Arm type", 16, None, True),
    ("Registry description", 46, None, True),
    ("Comparator?", 11, "yesno", False), ("Component concept", 24, None, False),
    ("Domain", 12, "domain", False), ("Dose", 14, None, False), ("Route", 10, None, False),
    ("Frequency", 12, None, False), ("Duration amount", 9, None, False),
    ("Duration unit", 9, "unit", False), ("End event", 16, None, False),
    ("End rule", 9, "end_rule", False),
]
ELEM_COLS = [
    ("Trial", 13, None, True), ("Primary outcome (registry)", 30, None, True),
    ("Time frame (registry)", 22, None, True), ("Parser hint, NOT gold", 22, None, True),
    ("Time zero: anchor event", 28, None, False),
    ("Acceptable alternatives (separate with ;)", 30, None, False),
    ("Follow-up horizon amount", 10, None, False), ("Follow-up horizon unit", 10, "unit", False),
    ("Follow-up end event", 18, None, False), ("Follow-up end rule", 9, "end_rule", False),
    ("Outcome horizon amount", 10, None, False), ("Outcome horizon unit", 10, "unit", False),
    ("Outcome end event", 18, None, False),
    ("Causal contrast", 16, "contrast", False), ("Contrast origin", 10, "origin", False),
    ("Contrast evidence (quote)", 30, None, False), ("Notes", 30, None, False),
]

INTRO = [
    "Gold annotation of trial protocols (concepts and target-trial elements)", True,
    "Read eval/gold/README.md first. Work from the registry text in this workbook only. Do not "
    "open any model output (runs/, eval/results/) before your annotation is final and handed in.",
    False,
    "Grey cells are given. Fill the yellow cells; use the drop-down lists where a cell has one. "
    "Leave a cell empty when the registry does not say.", False,
    "Criteria sheet: one row per concept. Each criterion has 3 rows; insert more rows (copy "
    "Trial and Criterion) when it needs more concepts, and leave unused rows empty. Rows with "
    "the same Trial, Criterion and Atom # form one atom: give the value and time constraint on "
    "the atom's first row. Criterion-level cells (atoms all/any, category, complexity, registry "
    "error) go on the criterion's first row. A criterion with no concept (purely administrative) "
    "keeps its first row with Category = administrative and no concept.", False,
    "Concept name: the shortest clinically meaningful noun phrase; expand abbreviations and add "
    "variant spellings to the Synonyms sheet. Anchors that mean randomization, enrollment or "
    "study entry are written time_zero.", False,
    "Arms sheet: one row per component (3 rows per arm; insert more if needed). Comparator? "
    "goes on the arm's first row.", False,
    "Elements sheet: one row per trial: time zero (your preferred anchor plus acceptable "
    "alternatives), follow-up, the primary outcome's horizon and end event, and the causal "
    "contrast (origin registry with a quote when the record states it, otherwise default). The "
    "parser hint shows what our parser read: it is not gold, overrule it when it is wrong.",
    False,
    "Registry errors: annotate what the registry says and describe the error in Registry error.",
    False,
    "Example (made up, not one of the trials): 'Serum lactate above 2 mmol/L within 6 hours "
    "before randomization' -> one row: Atom # 1, Concept name serum lactate, Domain Measurement, "
    "Negated no, Value comparator >, Value 2, Unit mmol/L, Time relation x_within_t_before_y, "
    "Window 6 hour, Anchor time_zero. See the green row at the top of the Criteria sheet.",
    False,
]
EXAMPLE_ROW = ["EXAMPLE", "I9", "inclusion",
               "Serum lactate above 2 mmol/L within 6 hours before randomization", 1,
               "serum lactate", "Measurement", "any", "no", ">", 2, None, "mmol/L",
               "above 2 mmol/L", "x_within_t_before_y", 6, "hour", "time_zero", "all",
               "clinical", "simple", None]


def _cell(ws, row, col, value=None, *, bold=False, fill=None):
    c = ws.cell(row=row, column=col, value=value)
    c.font = Font(name=FONT, bold=bold, size=10)
    c.alignment = Alignment(wrap_text=True, vertical="top")
    c.border = BOX
    if fill is not None:
        c.fill = fill
    return c


def _sheet(wb, title, cols, validations):
    ws = wb.create_sheet(title)
    for j, (h, w, lst, _) in enumerate(cols, 1):
        _cell(ws, 1, j, h, bold=True, fill=HEAD)
        ws.column_dimensions[ws.cell(row=1, column=j).column_letter].width = w
        if lst and lst not in validations:
            dv = DataValidation(type="list", formula1=f'"{LISTS[lst]}"', allow_blank=True,
                                showErrorMessage=True, error="Choose a value from the list.")
            validations[lst] = dv
    for dv in validations.values():
        ws.add_data_validation(dv)
    ws.freeze_panes = "E2"
    return ws


def _row(ws, r, cols, values, validations):
    for j, (_, _, lst, given) in enumerate(cols, 1):
        v = values[j - 1] if j - 1 < len(values) else None
        _cell(ws, r, j, v, fill=GIVEN if given else INPUT)
        if lst and not given:
            validations[lst].add(ws.cell(row=r, column=j).coordinate)


def build(path: Path) -> Path:
    temps = [json.loads(p.read_text("utf-8")) for p in sorted(TEMPLATES.glob("NCT*.json"))]
    wb = Workbook()
    ins = wb.active
    ins.title = "Instructions"
    ins.column_dimensions["A"].width = 120
    for i in range(0, len(INTRO), 2):
        c = _cell(ins, i // 2 + 1, 1, INTRO[i], bold=INTRO[i + 1])
        c.border = Border()
        ins.row_dimensions[i // 2 + 1].height = 15 * (len(INTRO[i]) // 115 + 1)

    who = wb.create_sheet("Annotator")
    who.column_dimensions["A"].width = 18
    who.column_dimensions["B"].width = 36
    for i, k in enumerate(("Initials", "Name", "Role", "Date"), 1):
        _cell(who, i, 1, k, bold=True)
        _cell(who, i, 2, None, fill=INPUT)

    v: dict = {}
    ws = _sheet(wb, "Criteria", CRIT_COLS, v)
    _row(ws, 2, CRIT_COLS, EXAMPLE_ROW, v)
    for j in range(1, len(CRIT_COLS) + 1):
        ws.cell(row=2, column=j).fill = EXAMPLE_FILL
    r = 3
    for t in temps:
        for c in t["criteria"]:
            for k in range(ROWS_PER_CRITERION):
                first = k == 0
                _row(ws, r, CRIT_COLS, [t["nct_id"], c["id"], c["kind"] if first else None,
                                        c["text"] if first else None], v)
                r += 1

    v = {}
    ws = _sheet(wb, "Arms", ARM_COLS, v)
    r = 2
    for t in temps:
        for a in t["treatment_strategies"]:
            desc = a.get("description") or "; ".join(a.get("intervention_text") or [])
            for k in range(ROWS_PER_ARM):
                first = k == 0
                _row(ws, r, ARM_COLS, [t["nct_id"], a["label"],
                                       a.get("arm_type") if first else None,
                                       desc if first else None], v)
                r += 1

    v = {}
    ws = _sheet(wb, "Elements", ELEM_COLS, v)
    for r, t in enumerate(temps, 2):
        po = t.get("primary_outcome") or {}
        hint = json.dumps(t.get("_parser_hint_not_gold") or {}, ensure_ascii=False)
        _row(ws, r, ELEM_COLS, [t["nct_id"], po.get("name"), po.get("time_frame"), hint], v)
        ws.row_dimensions[r].height = 60

    ws = wb.create_sheet("Registry text")
    ws.column_dimensions["A"].width = 13
    ws.column_dimensions["B"].width = 140
    _cell(ws, 1, 1, "Trial", bold=True, fill=HEAD)
    _cell(ws, 1, 2, "Detailed description (for time zero and the causal contrast)", bold=True,
          fill=HEAD)
    for r, t in enumerate(temps, 2):
        _cell(ws, r, 1, t["nct_id"], fill=GIVEN)
        _cell(ws, r, 2, t.get("detailed_description"), fill=GIVEN)
        ws.row_dimensions[r].height = min(400, 15 * (len(t.get("detailed_description") or "")
                                                     // 160 + 1))

    ws = wb.create_sheet("Synonyms")
    for j, (h, w) in enumerate((("Variant spelling", 30), ("Canonical name", 30)), 1):
        _cell(ws, 1, j, h, bold=True, fill=HEAD)
        ws.column_dimensions[ws.cell(row=1, column=j).column_letter].width = w
    for r in range(2, 42):
        for j in (1, 2):
            _cell(ws, r, j, None, fill=INPUT)

    wb.active = wb.index(wb["Instructions"])
    path.parent.mkdir(parents=True, exist_ok=True)
    wb.save(path)
    return path


# ---- reading a filled workbook -------------------------------------------------------------

def _rows(ws, cols):
    names = [c[0] for c in cols]
    for row in ws.iter_rows(min_row=2, values_only=True):
        d = {n: (row[i] if i < len(row) else None) for i, n in enumerate(names)}
        d = {k: (v.strip() if isinstance(v, str) else v) for k, v in d.items()}
        d = {k: (None if v == "" else v) for k, v in d.items()}
        if d["Trial"] and d["Trial"] != "EXAMPLE":
            yield d


_NOT_NUMBERS: list[str] = []  # text found where a number belongs, for the problem list


def _num(x):
    if x is None:
        return None
    try:
        f = float(x)
    except (TypeError, ValueError):
        _NOT_NUMBERS.append(str(x))
        return None
    return int(f) if f.is_integer() else f


def _dur(amount, unit):
    if amount is None:
        return None
    n = _num(amount)
    # a range or text ("24-168") is kept as written, with no amount, and listed as a problem
    return {"amount": n, "unit": unit} if n is not None else {
        "amount": None, "unit": unit, "text": str(amount)}


def _initials(who: dict) -> str:
    """The Initials cell, or the name's initials when that cell holds a title ("Dr.")."""
    raw = (who.get("Initials") or "").strip().rstrip(".")
    if raw and raw.isalpha() and raw.lower() not in {"dr", "prof", "mr", "ms", "mrs"}:
        return raw.upper()
    name = [w for w in (who.get("Name") or "").replace(".", " ").split()
            if w.lower() not in {"dr", "prof", "mr", "ms", "mrs"}]
    return "".join(w[0] for w in name).upper()


def _concept(name, domain):
    return {"name": name, "domain": domain}


def read(path: Path) -> tuple[list[dict], dict]:
    wb = load_workbook(path, data_only=True)
    who = {wb["Annotator"].cell(row=i, column=1).value: wb["Annotator"].cell(row=i, column=2).value
           for i in range(1, 5)}
    initials = _initials(who)
    if not initials:
        raise SystemExit("Annotator sheet: Initials and Name are empty")
    _NOT_NUMBERS.clear()
    temps = {p.stem: json.loads(p.read_text("utf-8")) for p in sorted(TEMPLATES.glob("NCT*.json"))}
    problems: list[str] = []

    atoms: dict = {}  # (trial, criterion) -> {atom#: atom}
    crit_fields: dict = {}
    for d in _rows(wb["Criteria"], CRIT_COLS):
        key = (d["Trial"], d["Criterion"])
        if key not in crit_fields:
            crit_fields[key] = d
        if not d["Concept name"]:
            continue
        if not d["Domain"]:
            problems.append(f"{key}: concept {d['Concept name']!r} has no domain")
        n = int(d["Atom #"] or 1)
        a = atoms.setdefault(key, {}).get(n)
        if a is None:
            a = {"concepts": [], "concept_logic": d["Concepts in atom: all/any"] or "any",
                 "value": None, "temporal": None, "negated": d["Negated"] == "yes"}
            if d["Value comparator"]:
                a["value"] = {"comparator": d["Value comparator"], "value": _num(d["Value"]),
                              "upper": _num(d["Upper (between)"]), "unit": d["Unit"],
                              "text": d["Value wording"]}
            if d["Time relation"]:
                a["temporal"] = {"relation": d["Time relation"],
                                 "window": _dur(d["Window amount"], d["Window unit"]),
                                 "anchor": d["Anchor"] or "time_zero"}
            atoms[key][n] = a
        a["concepts"].append(_concept(d["Concept name"], d["Domain"]))

    comps: dict = {}
    arm_first: dict = {}
    for d in _rows(wb["Arms"], ARM_COLS):
        key = (d["Trial"], str(d["Arm"]))
        arm_first.setdefault(key, d)
        if d["Component concept"]:
            comps.setdefault(key, []).append({
                "concept": _concept(d["Component concept"], d["Domain"] or "Drug"),
                "dose": d["Dose"], "route": d["Route"], "frequency": d["Frequency"],
                "duration": _dur(d["Duration amount"], d["Duration unit"]),
                "end_event": d["End event"], "end_rule": d["End rule"]})
    elems = {d["Trial"]: d for d in _rows(wb["Elements"], ELEM_COLS)}

    out = []
    for nct, t in temps.items():
        g = json.loads(json.dumps(t))
        g["annotator"] = initials
        for c in g["criteria"]:
            f = crit_fields.get((nct, c["id"]), {})
            c["atoms"] = [atoms[(nct, c["id"])][n] for n in sorted(atoms.get((nct, c["id"]), {}))]
            c["atom_logic"] = f.get("Atoms in criterion: all/any") or "all"
            c["category"] = f.get("Category")
            c["complexity"] = f.get("Complexity")
            c["registry_error"] = f.get("Registry error")
            if not c["category"]:
                problems.append(f"{nct} {c['id']}: category is empty")
        for a in g["treatment_strategies"]:
            f = arm_first.get((nct, str(a["label"])), {})
            a["is_comparator"] = {"yes": True, "no": False}.get(f.get("Comparator?"))
            a["components"] = comps.get((nct, str(a["label"])), [])
            if a["is_comparator"] is None:
                problems.append(f"{nct} arm {a['label']}: Comparator? is empty")
        e = elems.get(nct, {})
        alts = [x.strip() for x in (e.get("Acceptable alternatives (separate with ;)") or "")
                .split(";") if x.strip()]
        g["time_zero"] = {**g["time_zero"], "anchor_event": e.get("Time zero: anchor event"),
                          "acceptable_alternatives": alts}
        g["follow_up"] = {"horizon": _dur(e.get("Follow-up horizon amount"),
                                          e.get("Follow-up horizon unit")),
                          "end_event": e.get("Follow-up end event"),
                          "end_rule": e.get("Follow-up end rule")}
        g["primary_outcome"] = {**g["primary_outcome"],
                                "horizon": _dur(e.get("Outcome horizon amount"),
                                                e.get("Outcome horizon unit")),
                                "end_event": e.get("Outcome end event")}
        g["causal_contrast"] = {"value": e.get("Causal contrast"),
                                "origin": e.get("Contrast origin"),
                                "evidence": e.get("Contrast evidence (quote)")}
        g["notes"] = e.get("Notes") or ""
        for k, label in (("anchor_event", "time zero"),):
            if not g["time_zero"][k]:
                problems.append(f"{nct}: {label} is empty")
        if not g["causal_contrast"]["value"]:
            problems.append(f"{nct}: causal contrast is empty")
        out.append(g)
    problems += [f"not a number, kept as text: {x!r}" for x in _NOT_NUMBERS]
    syn = {}
    for row in wb["Synonyms"].iter_rows(min_row=2, values_only=True):
        if row[0] and row[1]:
            syn[str(row[0]).strip()] = str(row[1]).strip()
    return out, {"initials": initials, "who": who, "synonyms": syn, "problems": problems}


def main(argv: list[str]) -> int:
    if argv[:1] == ["build"]:
        p = Path(argv[1]) if len(argv) > 1 else GOLD / "gold_annotation.xlsx"
        print(f"wrote {build(p)}")
        return 0
    if argv[:1] == ["read"] and len(argv) == 2:
        rows, meta = read(Path(argv[1]))
        for p in meta["problems"]:
            print(f"- {p}")
        for g in rows:
            dest = GOLD / f"{g['nct_id']}.{meta['initials']}.json"
            dest.write_text(json.dumps(g, indent=2, ensure_ascii=False) + "\n", "utf-8")
        if meta["synonyms"]:
            (GOLD / f"synonyms.{meta['initials']}.json").write_text(
                json.dumps(meta["synonyms"], indent=2, ensure_ascii=False) + "\n", "utf-8")
        print(f"{len(rows)} trial file(s) written to {GOLD} as <NCT>.{meta['initials']}.json; "
              f"{len(meta['problems'])} item(s) still empty")
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
