"""SCORING item 40, E-A: the clinician's emulability labels for the 22 trials.

``python eval/emulability.py template`` writes ``eval/reference/emulability.json`` with every
trial's registry identity and empty labels (it refuses to overwrite a file that has labels).
``python eval/emulability.py check`` says what is still missing or invalid, and prints each
trial's derived label once the file is complete.
``python eval/emulability.py xlsx`` writes the clinician's workbook
(``eval/reference/emulability_rating.xlsx``); ``python eval/emulability.py from-xlsx <file>``
turns a filled workbook into ``emulability.json`` and checks it (refused once it is frozen);
``--out <json>`` writes a second rater's labels elsewhere.
The file never holds anything the pipeline
produced (drafts, concepts, gate results, counts by arm, estimates), and no part of the
pipeline reads it.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LABELS = ROOT / "eval/reference/emulability.json"
SELECTION = ROOT / "eval/reference/replay_selection.json"
XLSX = ROOT / "eval/reference/emulability_rating.xlsx"
# Item 39's held-out breadth set: the breadth trials with a verified estimate (item 13).
BREADTH = ["NCT02467621", "NCT05277896", "NCT00314704", "NCT03096314", "NCT02509078",
           "NCT04010630", "NCT03872011", "NCT00148278", "NCT01760967", "NCT01284452"]
COMPONENTS = {
    "treatment": "the intervention strategy (each drug, procedure or approach it is made of)",
    "comparator": "the comparator strategy (placebo or usual care counts as emulable when "
                  "'not receiving the treatment' can be defined)",
    "primary_outcome": "the primary outcome, including its time frame",
    "population_time_zero": "the eligible population and the moment follow-up starts",
}
VALUES = ("emulable", "not_emulable")


def template() -> dict:
    sel = json.loads(SELECTION.read_text(encoding="utf-8"))["candidates"]
    by_id = {r["nct_id"]: r for r in sel}
    core = sorted(r["nct_id"] for r in sel if r.get("core") is True)
    trials = []
    for set_name, ids in (("core", core), ("breadth", BREADTH)):
        for nct in ids:
            r = by_id[nct]
            trials.append({
                "nct_id": nct, "acronym": r.get("acronym"), "title": r.get("title"),
                "set": set_name, "registry": f"https://clinicaltrials.gov/study/{nct}",
                "components": {k: {"label": None, "reason": ""} for k in COMPONENTS},
                "notes": ""})  # fmt: skip
    return {"_about": "SCORING item 40, E-A. Fill per eval/reference/"
                      "emulability_instructions.md. Labels: 'emulable' or 'not_emulable', "
                      "each with a one-line reason.",
            "database": "MIMIC-IV 3.1, OMOP CDM 5.4",
            "rater": {"name": "", "role": "", "date": ""},
            "second_rater": None, "trials": trials}


def problems(d: dict) -> list[str]:
    out = []
    if not (d.get("rater") or {}).get("name") or not d["rater"].get("date"):
        out.append("rater: name and date are required")
    seen = set()
    for t in d.get("trials", []):
        nct = t.get("nct_id")
        seen.add(nct)
        for k in COMPONENTS:
            c = (t.get("components") or {}).get(k) or {}
            if c.get("label") not in VALUES:
                out.append(f"{nct} {k}: label must be one of {', '.join(VALUES)}")
            if not str(c.get("reason") or "").strip():
                out.append(f"{nct} {k}: a reason is required")
    missing = ({*BREADTH} | {t["nct_id"] for t in template()["trials"]}) - seen
    out += [f"{n}: trial missing from the file" for n in sorted(missing)]
    return out


def trial_label(t: dict) -> str:
    """Emulable when every component is (size is S8's job, not the label's)."""
    labels = [t["components"][k]["label"] for k in COMPONENTS]
    return "emulable" if all(x == "emulable" for x in labels) else "not_emulable"


def main() -> None:
    cmd = sys.argv[1] if len(sys.argv) > 1 else "check"
    if cmd in ("xlsx", "from-xlsx"):
        sys.path.insert(0, str(Path(__file__).parent))
        import emulability_xlsx as ex

        if cmd == "xlsx":
            print(f"wrote {ex.build(XLSX)}")
            return
        d = ex.read(Path(sys.argv[2]))
        if "--out" in sys.argv:  # a second rater's labels, kept apart from the frozen ones
            out = Path(sys.argv[sys.argv.index("--out") + 1])
            if out.resolve() == LABELS.resolve():
                sys.exit("--out must not be the frozen labels file")
            out.write_text(json.dumps(d, indent=2, ensure_ascii=False) + "\n", "utf-8")
            p = problems(d)
            print(f"wrote {out}; {len(p)} item(s) to complete")
            print("\n".join(f"- {x}" for x in p))
            return
        if LABELS.exists() and any(c["label"] for t in json.loads(LABELS.read_text("utf-8"))
                                   ["trials"] for c in t["components"].values()):  # fmt: skip
            sys.exit(f"{LABELS} is frozen (SCORING item 40): use --out for another rater")
        LABELS.write_text(json.dumps(d, indent=2, ensure_ascii=False) + "\n", "utf-8")
        print(f"wrote {LABELS}")
        cmd = "check"
    if cmd == "template":
        if LABELS.exists() and any(c["label"] for t in json.loads(LABELS.read_text("utf-8"))
                                   ["trials"] for c in t["components"].values()):  # fmt: skip
            sys.exit(f"{LABELS} already has labels: not overwritten")
        LABELS.write_text(json.dumps(template(), indent=2, ensure_ascii=False) + "\n", "utf-8")
        print(f"wrote {LABELS}")
        return
    d = json.loads(LABELS.read_text(encoding="utf-8"))
    p = problems(d)
    if p:
        print(f"{len(p)} item(s) to complete:")
        print("\n".join(f"- {x}" for x in p))
        sys.exit(1)
    for t in d["trials"]:
        print(f"{t['nct_id']} ({t['set']}): {trial_label(t)}")


if __name__ == "__main__":
    main()
