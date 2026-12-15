"""Merge the adjudicated gold annotation (SCORING item 42) into ``eval/gold/<NCT>.gold.json``.

    uv run python eval/gold_adjudicate.py [--file <checked.xlsx>] [--preview] [--a HR --b AQ]

Reads the two annotations, ``eval/gold/adjudication.xlsx`` (decision per disagreement and the
investigator's check) and ``eval/gold/adjudication_llm.json`` (the edited versions). Every row
must be checked ("confirm", or "change" with the Decision cell set to the annotator to keep)
before the gold is written; ``--preview`` writes to ``eval/gold/preview/`` without that check.
A "change" to a new edit, or "needs clinician", stops the merge and is listed.

Items both annotators agree on are taken from annotator a. Synonyms: the union of both
annotators' tables; a variant they map to different names takes the checked workbook's
"Synonym decisions" sheet, if it has one, else it is left out (listed).
"""

from __future__ import annotations

import copy
import json
import sys
from pathlib import Path

from openpyxl import load_workbook

ROOT = Path(__file__).resolve().parent.parent
GOLD = ROOT / "eval" / "gold"
sys.path.insert(0, str(ROOT / "eval"))
from phase0_scoring import norm_text  # noqa: E402

NAMES = {"Lyu et al.": "NCT03872011"}


def main(argv: list[str]) -> int:
    preview = "--preview" in argv
    la = argv[argv.index("--a") + 1] if "--a" in argv else "HR"
    lb = argv[argv.index("--b") + 1] if "--b" in argv else "AQ"
    llm = json.loads((GOLD / "adjudication_llm.json").read_text("utf-8"))["decisions"]
    xlsx = Path(argv[argv.index("--file") + 1]) if "--file" in argv else GOLD / "adjudication.xlsx"
    wbk = load_workbook(xlsx, data_only=True)
    ws = wbk["Disagreements"]
    chosen = {}
    if "Synonym decisions" in wbk.sheetnames:
        for r in wbk["Synonym decisions"].iter_rows(min_row=2, values_only=True):
            if r and r[0] and r[3]:
                chosen[norm_text(r[0])] = norm_text(r[3])
    rows, stop = [], []
    for r in ws.iter_rows(min_row=2, values_only=True):
        if r[0] is None:
            continue
        rid, decision, check = str(r[0]), r[7], (r[10] or "").strip().lower()
        if not preview:
            if check not in ("confirm", "change"):
                stop.append(f"#{rid}: investigator check is '{check or 'empty'}'")
            elif check == "change" and decision == llm[rid]["decision"]:
                stop.append(f"#{rid}: 'change' but the Decision is unchanged; note: {r[11]}")
            elif decision == "edit" and llm[rid]["decision"] != "edit":
                stop.append(f"#{rid}: a new edit must be written into adjudication_llm.json")
        rows.append({"id": rid, "nct": NAMES.get(r[1], r[1]), "element": r[2], "item": r[3],
                     "decision": decision, "check": check or None})
    if stop:
        print("Not merged:\n" + "\n".join(f"- {x}" for x in stop))
        return 1

    out_dir = GOLD / "preview" if preview else GOLD
    out_dir.mkdir(exist_ok=True)
    ncts = sorted({p.name.split(".")[0] for p in GOLD.glob(f"NCT*.{la}.json")})
    for nct in ncts:
        a = json.loads((GOLD / f"{nct}.{la}.json").read_text("utf-8"))
        b = json.loads((GOLD / f"{nct}.{lb}.json").read_text("utf-8"))
        g = copy.deepcopy(a)
        side = {la: a, lb: b}
        log = []
        for x in (x for x in rows if x["nct"] == nct):
            d, e = x["decision"], llm[x["id"]].get("edit")
            if x["element"] == "criterion":
                i = next(i for i, c in enumerate(g["criteria"]) if c["id"] == x["item"])
                src = e if d == "edit" else next(c for c in side[d]["criteria"]
                                                 if c["id"] == x["item"])
                g["criteria"][i] = {**g["criteria"][i], **{k: copy.deepcopy(src[k]) for k in (
                    "atoms", "atom_logic", "category", "complexity", "registry_error")}}
            elif x["element"] == "complexity":
                i = next(i for i, c in enumerate(g["criteria"]) if c["id"] == x["item"])
                g["criteria"][i]["complexity"] = next(
                    c for c in side[d]["criteria"] if c["id"] == x["item"])["complexity"]
            elif x["element"] == "arm":
                i = next(i for i, s in enumerate(g["treatment_strategies"])
                         if str(s["label"]) == str(x["item"]))
                src = e if d == "edit" else next(s for s in side[d]["treatment_strategies"]
                                                 if str(s["label"]) == str(x["item"]))
                g["treatment_strategies"][i] = copy.deepcopy(src)
            else:
                key = {"time zero": "time_zero", "follow-up": "follow_up",
                       "primary outcome": "primary_outcome",
                       "causal contrast": "causal_contrast"}[x["element"]]
                g[key] = copy.deepcopy(e) if d == "edit" else {**g[key], **copy.deepcopy(
                    side[d][key])}
            log.append({"id": int(x["id"]), "element": x["element"], "item": x["item"],
                        "decision": d, "check": x["check"]})
        g["annotator"] = f"{la}+{lb} adjudicated"
        g["adjudication"] = {"scoring_item": 42, "first_pass": "LLM (Claude Opus 5.5)",
                             "check": "investigator", "items": log}
        (out_dir / f"{nct}.gold.json").write_text(
            json.dumps(g, indent=2, ensure_ascii=False) + "\n", "utf-8")

    syn, clash = {}, set()
    for who in (la, lb):
        p = GOLD / f"synonyms.{who}.json"
        for k, v in (json.loads(p.read_text("utf-8")) if p.exists() else {}).items():
            k, v = norm_text(k), norm_text(v)
            if k and v and k != v:
                if k in syn and syn[k] != v:
                    clash.add(k)
                syn.setdefault(k, v)
    for k in clash:
        syn.pop(k)
        if k in chosen:
            syn[k] = chosen[k]
    clash -= set(chosen)
    (out_dir / "synonyms.json").write_text(
        json.dumps(dict(sorted(syn.items())), indent=2, ensure_ascii=False) + "\n", "utf-8")
    print(f"{len(ncts)} gold files and {len(syn)} synonyms -> {out_dir}"
          + (f"; variants left out (mapped differently): {sorted(clash)}" if clash else ""))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
