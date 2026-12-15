"""Audit of the core runs' design and concept decisions (SCORING items 33 and 46).

On Hellbender (reads the runs' checkpoints; no patient rows, no counts, no estimates):

    uv run python eval/audit_sample.py export --out runs/results/audit_export.json

On the PC, after copying that file to eval/results/:

    uv run python eval/audit_sample.py build eval/results/audit_export.json

``export`` draws a seeded random sample of the core trials (the same trials in both arms) and
takes every review a rule flagged in the rule-book arm. For each sampled trial it writes the
design (arms, time zero, outcome, follow-up, grace, confounders), the eligibility criteria with
their compile status, the concept sets with the chosen standard concept names, and the
agents' own notes (Repair, autonomous rules, rule book, Protocol Auditor). ``build`` turns it
into ``eval/audit/audit_workbook.xlsx`` for the auditor.
"""

from __future__ import annotations

import json
import random
import sys
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.worksheet.datavalidation import DataValidation

sys.path.insert(0, str(Path(__file__).parent))

ROOT = Path(__file__).resolve().parents[1]
RUNS = {"autonomous": "mimic-autonomous-2", "rule book": "mimic-secondary"}
SEED, SHARE = 20261215, 0.2
RATINGS = "appropriate,questionable,wrong"


def _design(st: dict) -> dict:
    from export_designs import summarise
    p = st.get("protocol") or {}
    d = summarise(p, st.get("status"), st.get("spec"))
    conf = [c.get("name") for c in (p.get("assignment") or {}).get("confounders") or []]
    keys = ("treatment", "comparator", "time_zero", "time_zero_origin", "grace_period",
            "outcome", "horizon", "contrast", "estimand", "immortal_time")
    out = {k: "; ".join(map(str, d[k])) if isinstance(d.get(k), list) else d.get(k)
           for k in keys}
    return {**out, "confounders": ", ".join(x for x in conf if x) or "(none)"}


def _criteria(st: dict) -> list[dict]:
    comp = {c["id"]: c for c in (st.get("compiled") or {}).get("criteria") or []}
    out = []
    for c in (st.get("protocol") or {}).get("eligibility") or []:
        k = comp.get(c["id"], {})
        out.append({"id": c["id"], "kind": c["kind"], "text": c["text"],
                    "status": k.get("status", "not compiled (run ended earlier)"),
                    "as compiled": "; ".join(k.get("description") or k.get("reasons") or [])})
    return out


def _concepts(st: dict) -> list[dict]:
    out = []
    for s in (st.get("book") or {}).get("sets") or []:
        names = {c["concept_id"]: c["concept_name"] for c in s.get("candidates") or []}
        chosen = [names.get(i, str(i)) for i in s.get("concept_ids") or []]
        out.append({"key": s["key"], "protocol name": s["concept_name"], "domain": s["domain"],
                    "status": s["status"], "reviewer": s.get("reviewer") or "",
                    "chosen": "; ".join(chosen) or "(none)", "note": s.get("note") or ""})
    return out


def export(out: Path, base: Path = ROOT / "runs") -> dict:
    from export_designs import final_state
    core = sorted(p.name for p in (base / RUNS["autonomous"]).glob("NCT*") if p.is_dir())
    k = max(1, round(SHARE * len(core) + 0.499))  # about 20%, rounded up
    sample = sorted(random.Random(SEED).sample(core, k))
    res = {"seed": SEED, "core": core, "sample": sample, "trials": [], "flagged": []}
    for arm, run in RUNS.items():
        for nct in sorted(p.name for p in (base / run).glob("NCT*") if p.is_dir()):
            st = final_state(base / run / nct)
            if st is None:
                continue
            if nct in sample:
                res["trials"].append({
                    "arm": arm, "nct": nct, "status": st.get("status"),
                    "stop_reason": st.get("stop_reason") or "", "design": _design(st),
                    "criteria": _criteria(st), "concepts": _concepts(st),
                    "notes": {k: st.get(k) or "" for k in ("repair_md", "autonomy_md",
                                                           "rulebook_md", "audit_md")}})
            for r in st.get("reviews") or []:
                if r.get("auto") is False and "rule-book flags" in (r.get("decision") or ""):
                    res["flagged"].append({"arm": arm, "nct": nct, **{
                        k: r.get(k) for k in ("stage", "decision", "note")}})
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(res, indent=2, ensure_ascii=False, default=str) + "\n", "utf-8")
    print(f"sample {sample} of {len(core)} core trials; {len(res['trials'])} trial-arms; "
          f"{len(res['flagged'])} flagged reviews -> {out}")
    return res


def _sheet(wb, title, cols, rows, rate=True):
    ws = wb.create_sheet(title)
    hdr = cols + ([("Audit rating", 16), ("Audit note", 40)] if rate else [])
    for j, (h, w) in enumerate(hdr, 1):
        c = ws.cell(row=1, column=j, value=h)
        c.font = Font(name="Arial", bold=True)
        c.fill = PatternFill("solid", fgColor="D9E1F2")
        ws.column_dimensions[c.column_letter].width = w
    dv = DataValidation(type="list", formula1=f'"{RATINGS}"', allow_blank=True)
    ws.add_data_validation(dv)
    for i, r in enumerate(rows, 2):
        for j, v in enumerate(r, 1):
            c = ws.cell(row=i, column=j, value=v)
            c.font = Font(name="Arial", size=10)
            c.alignment = Alignment(wrap_text=True, vertical="top")
        if rate:
            for j in (len(cols) + 1, len(cols) + 2):
                ws.cell(row=i, column=j).fill = PatternFill("solid", fgColor="FFF2CC")
            dv.add(ws.cell(row=i, column=len(cols) + 1).coordinate)
    ws.freeze_panes = "A2"
    return ws


def build(src: Path, out: Path = ROOT / "eval" / "audit" / "audit_workbook.xlsx") -> Path:
    d = json.loads(src.read_text("utf-8"))
    if out.exists():
        raise SystemExit(f"{out} exists; it may hold ratings. Move it first.")
    wb = Workbook()
    ins = wb.active
    ins.title = "Instructions"
    for i, t in enumerate([
        "Audit of the pipeline's design and concept decisions (SCORING items 33 and 46)",
        f"Sample: {', '.join(d['sample'])}, drawn at random (seed {d['seed']}) from the "
        f"{len(d['core'])} core trials, in both arms; plus every review a rule flagged.",
        "For each row, judge whether the decision is clinically and methodologically sound "
        "for emulating this trial in MIMIC-IV: 'appropriate', 'questionable' (defensible but "
        "you would have chosen otherwise) or 'wrong'. Add a note for anything not appropriate.",
        "Judge the decision, not the result: no estimates are shown, and none should be "
        "looked up while auditing.",
        "The audit is reported as it is; it does not change the scored runs.",
    ], 1):
        c = ins.cell(row=i, column=1, value=t)
        c.font = Font(name="Arial", size=10, bold=i == 1)
        c.alignment = Alignment(wrap_text=True)
    ins.column_dimensions["A"].width = 110
    who = wb.create_sheet("Auditor")
    for i, t in enumerate(["Name", "Role", "Date"], 1):
        who.cell(row=i, column=1, value=t).font = Font(name="Arial", bold=True)
        who.cell(row=i, column=2).fill = PatternFill("solid", fgColor="FFF2CC")
    who.column_dimensions["B"].width = 40
    design_rows, crit_rows, conc_rows, note_rows = [], [], [], []
    for t in d["trials"]:
        tag = (t["arm"], t["nct"])
        for k, v in t["design"].items():
            design_rows.append([*tag, k, str(v)])
        for c in t["criteria"]:
            crit_rows.append([*tag, c["id"], c["kind"], c["text"], c["status"], c["as compiled"]])
        for c in t["concepts"]:
            conc_rows.append([*tag, c["key"], c["protocol name"], c["domain"], c["status"],
                              c["chosen"], c["reviewer"], c["note"]])
        for k, v in t["notes"].items():
            if v:
                note_rows.append([*tag, k.replace("_md", ""), v[:32000]])
        note_rows.append([*tag, "run status", f"{t['status']} {t['stop_reason']}".strip()])
    a = [("Arm", 11), ("Trial", 13)]
    _sheet(wb, "Design", a + [("Element", 20), ("Decision", 70)], design_rows)
    _sheet(wb, "Criteria", a + [("ID", 6), ("Kind", 10), ("Registry text", 50), ("Status", 14),
                                ("As compiled", 50)], crit_rows)
    _sheet(wb, "Concepts", a + [("Set", 22), ("Protocol name", 26), ("Domain", 12),
                                ("Status", 12), ("Chosen standard concepts", 50),
                                ("Decided by", 14), ("Why (rule note)", 40)], conc_rows)
    _sheet(wb, "Flagged reviews", a + [("Stage", 10), ("Decision", 50), ("Reasons", 60)],
           [[f["arm"], f["nct"], f["stage"], f["decision"], f["note"]] for f in d["flagged"]])
    _sheet(wb, "Agent notes", a + [("Source", 14), ("Text (for reference)", 110)], note_rows,
           rate=False)
    out.parent.mkdir(parents=True, exist_ok=True)
    wb.save(out)
    print(f"{out}: design {len(design_rows)}, criteria {len(crit_rows)}, concepts "
          f"{len(conc_rows)}, flagged {len(d['flagged'])} rows")
    return out


def main(argv: list[str]) -> int:
    if argv[0] == "export":
        export(Path(argv[argv.index("--out") + 1]) if "--out" in argv
               else ROOT / "runs" / "results" / "audit_export.json")
    else:
        build(Path(argv[1]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
