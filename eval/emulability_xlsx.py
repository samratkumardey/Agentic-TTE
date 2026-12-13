"""SCORING item 40, E-A: the emulability labels as an Excel workbook for the clinician.

``build(path)`` writes the workbook (instructions with a fictional example, the rater's
details, and one row per trial with drop-down labels). ``read(path)`` turns a filled
workbook into the JSON structure of ``eval/reference/emulability.json``. The workbook holds
only each trial's registry identity, never anything the pipeline produced.
"""

from __future__ import annotations

from pathlib import Path

from emulability import COMPONENTS, template
from openpyxl import Workbook, load_workbook
from openpyxl.comments import Comment
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.worksheet.datavalidation import DataValidation

PARTS = {  # component key -> column heading in the workbook
    "treatment": "Treatment",
    "comparator": "Comparator",
    "primary_outcome": "Primary outcome",
    "population_time_zero": "Population and start of follow-up",
}
CHOICES = {"emulable": "emulable", "not emulable": "not_emulable"}
FIRST_ROW = 3  # trials start here on the Labels sheet
FONT = "Arial"
INPUT = PatternFill("solid", fgColor="FFF2CC")  # cells the rater fills in
HEAD = PatternFill("solid", fgColor="D9E1F2")
THIN = Side(style="thin", color="BFBFBF")
BOX = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)

INTRO = [
    ("Emulability labels for 22 randomized trials (SCORING item 40, E-A)", True),
    ("For each trial the question is: could this trial's target trial be emulated from what "
     "MIMIC-IV records?", False),
    ("MIMIC-IV 3.1 holds the structured records of ICU and hospital stays at Beth Israel "
     "Deaconess Medical Center, Boston, 2008 to 2022, here converted to the OMOP common data "
     "model. It includes diagnoses, procedures, medication orders and infusions, laboratory "
     "results, charted vital signs and scores, ventilation, admissions, ICU stays, and death "
     "(in hospital, and after discharge from state records for up to one year). This OMOP "
     "version does not include clinical notes, imaging, infusion rates (only amounts) or urine "
     "output.", False),
    ("", False),
    ("How to fill in the Labels sheet", True),
    ("1. Open each trial's registry page (the link in its row) and the main publication if you "
     "need it.", False),
    ("2. For each of the four parts, choose 'emulable' or 'not emulable' from the drop-down "
     "list, and write a one-line reason.", False),
    ("   Treatment: is the intervention recorded well enough to know who received it, and "
     "when?", False),
    ("   Comparator: is the comparator recorded, or, for placebo or usual care, can 'not "
     "receiving the treatment' be defined?", False),
    ("   Primary outcome: is the primary outcome recorded, within its time frame?", False),
    ("   Population and start of follow-up: can the eligible patients and the moment "
     "follow-up starts be identified?", False),
    ("3. Judge whether the data can express it, not whether enough patients exist (sample "
     "size is checked separately).", False),
    ("4. A close substitute counts as not emulable if the trial's published result would not "
     "apply to it (for example a different drug class or a different outcome definition).",
     False),
    ("5. If you are unsure, choose the label you think more likely and say so in the reason.",
     False),
    ("6. Fill in your name, role and the date on the Rater sheet.", False),
    ("", False),
    ("Please do not look at anything this project's pipeline produced (drafted protocols, "
     "concept choices, gate results, run reports, counts by arm or estimates). Judge each trial "
     "from the registry, the publication, your clinical knowledge and MIMIC-IV's documentation "
     "(https://mimic.mit.edu).", True),
    ("", False),
    ("Legend: yellow cells are the only cells to fill in. 'Trial result' is calculated from "
     "your four labels.", False),
    ("", False),
    ("Example (a made-up trial, not one of the 22):", True),
]
EXAMPLE = [  # part, label, reason
    ("Treatment", "emulable", "Drug A is given intravenously; recorded in medication orders"),
    ("Comparator", "emulable", "Placebo: patients who do not receive drug A"),
    ("Primary outcome", "not emulable", "Quality of life at 6 months is not recorded"),
    ("Population and start of follow-up", "emulable",
     "Adults admitted to the ICU with the condition; follow-up starts at ICU admission"),
]


def _cell(ws, ref, value, *, bold=False, fill=None, wrap=True, size=10):
    c = ws[ref]
    c.value = value
    c.font = Font(name=FONT, bold=bold, size=size)
    c.alignment = Alignment(wrap_text=wrap, vertical="top")
    if fill is not None:
        c.fill = fill
    return c


def _col(i: int) -> str:
    from openpyxl.utils import get_column_letter

    return get_column_letter(i)


def build(path: Path) -> Path:
    wb = Workbook()
    ins = wb.active
    ins.title = "Instructions"
    ins.column_dimensions["A"].width = 34
    ins.column_dimensions["B"].width = 16
    ins.column_dimensions["C"].width = 80
    r = 1
    for text, bold in INTRO:
        ins.merge_cells(f"A{r}:C{r}")
        _cell(ins, f"A{r}", text, bold=bold, size=12 if r == 1 else 10)
        if len(text) > 110:
            ins.row_dimensions[r].height = 15 * (len(text) // 110 + 1)
        r += 1
    for j, h in enumerate(("Part", "Label", "Reason"), 1):
        _cell(ins, f"{_col(j)}{r}", h, bold=True, fill=HEAD).border = BOX
    for part, label, reason in EXAMPLE:
        r += 1
        for j, v in enumerate((part, label, reason), 1):
            _cell(ins, f"{_col(j)}{r}", v).border = BOX

    rater = wb.create_sheet("Rater")
    rater.column_dimensions["A"].width = 16
    rater.column_dimensions["B"].width = 40
    _cell(rater, "A1", "Rater (fill in the yellow cells)", bold=True)
    for i, k in enumerate(("Name", "Role", "Date"), 2):
        _cell(rater, f"A{i}", k, bold=True).border = BOX
        _cell(rater, f"B{i}", None, fill=INPUT).border = BOX
    rater["B4"].number_format = "yyyy-mm-dd"

    ws = wb.create_sheet("Labels")
    fixed = [("#", 5), ("NCT ID", 14), ("Acronym", 13), ("Title", 46), ("Registry", 16)]
    for j, (h, w) in enumerate(fixed, 1):
        ws.merge_cells(f"{_col(j)}1:{_col(j)}2")
        _cell(ws, f"{_col(j)}1", h, bold=True, fill=HEAD).border = BOX
        ws.column_dimensions[_col(j)].width = w
    j = len(fixed) + 1
    label_cols = []
    for part in PARTS.values():
        ws.merge_cells(f"{_col(j)}1:{_col(j + 1)}1")
        _cell(ws, f"{_col(j)}1", part, bold=True, fill=HEAD).border = BOX
        _cell(ws, f"{_col(j)}2", "Label", bold=True, fill=HEAD).border = BOX
        _cell(ws, f"{_col(j + 1)}2", "Reason (one line)", bold=True, fill=HEAD).border = BOX
        ws.column_dimensions[_col(j)].width = 14
        ws.column_dimensions[_col(j + 1)].width = 40
        label_cols.append(_col(j))
        j += 2
    notes, result = _col(j), _col(j + 1)
    for c, h, w in ((notes, "Notes (optional)", 30), (result, "Trial result", 14)):
        ws.merge_cells(f"{c}1:{c}2")
        _cell(ws, f"{c}1", h, bold=True, fill=HEAD).border = BOX
        ws.column_dimensions[c].width = w
    ws[f"{result}1"].comment = Comment(
        "Calculated: 'emulable' when all four parts are emulable, 'not emulable' when any is, "
        "'incomplete' until all four are labelled.", "Agentic-TTE")
    dv = DataValidation(type="list", formula1='"emulable,not emulable"', allow_blank=True,
                        showErrorMessage=True, errorTitle="Label",
                        error="Choose 'emulable' or 'not emulable' from the list.")
    ws.add_data_validation(dv)

    trials = sorted(template()["trials"], key=lambda t: t["nct_id"])  # no set shown
    for i, t in enumerate(trials):
        row = FIRST_ROW + i
        for c, v in zip("ABCD", (i + 1, t["nct_id"], t["acronym"] or "", t["title"]),
                        strict=True):
            _cell(ws, f"{c}{row}", v).border = BOX
        link = _cell(ws, f"E{row}", "Open registry")
        link.hyperlink = t["registry"]
        link.font = Font(name=FONT, size=10, color="0563C1", underline="single")
        link.border = BOX
        for c in label_cols:
            reason = _col(ws[f"{c}{row}"].column + 1)
            for ref in (f"{c}{row}", f"{reason}{row}"):
                _cell(ws, ref, None, fill=INPUT).border = BOX
            dv.add(f"{c}{row}")
        _cell(ws, f"{notes}{row}", None, fill=INPUT).border = BOX
        any_not = ",".join(f'{c}{row}="not emulable"' for c in label_cols)
        filled = ",".join(f"{c}{row}" for c in label_cols)
        _cell(ws, f"{result}{row}",
              f'=IF(COUNTA({filled})<4,"incomplete",IF(OR({any_not}),"not emulable",'
              f'"emulable"))').border = BOX
        ws.row_dimensions[row].height = 45
    ws.freeze_panes = "F3"
    wb.active = wb.index(ws)
    wb.calculation.fullCalcOnLoad = True  # Excel computes 'Trial result' on opening
    path.parent.mkdir(parents=True, exist_ok=True)
    wb.save(path)
    return path


def read(path: Path) -> dict:
    """The filled workbook as the JSON structure (labels 'emulable' / 'not_emulable'); a value
    that is not one of the two is kept as written so ``problems`` reports it."""
    wb = load_workbook(path, data_only=True)
    rater, ws = wb["Rater"], wb["Labels"]
    date = rater["B4"].value
    out = template()
    out["rater"] = {"name": str(rater["B2"].value or "").strip(),
                    "role": str(rater["B3"].value or "").strip(),
                    "date": date.date().isoformat() if hasattr(date, "date")
                    else str(date or "").strip()}  # fmt: skip
    by_id = {t["nct_id"]: t for t in out["trials"]}
    cols = list(PARTS)
    row = FIRST_ROW
    while ws[f"B{row}"].value:
        t = by_id.get(str(ws[f"B{row}"].value).strip())
        if t is not None:
            for k, key in enumerate(cols):
                c = 6 + 2 * k
                raw = str(ws.cell(row, c).value or "").strip().lower()
                t["components"][key] = {
                    "label": CHOICES.get(raw, raw or None),
                    "reason": str(ws.cell(row, c + 1).value or "").strip()}
            t["notes"] = str(ws.cell(row, 6 + 2 * len(cols)).value or "").strip()
        row += 1
    assert set(cols) == set(COMPONENTS)
    return out
