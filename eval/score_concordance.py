"""E5: agreement of the Replay with the trials' published results (eval/SCORING.md R4), by the
Concordance agent (``agentic_tte.agents.concordance``).

    uv run python eval/score_concordance.py runs/<label> [--confirm <orientation.json>]
                                            [--out DIR]

``runs/<label>/<NCT>/result.json`` is written by ``agentic-tte replay`` when a run finishes.
Every trial of a set is scored, whether or not it has a run: a missing or failed run counts
as no agreement (R4). Sets come from ``eval/reference/replay_selection.json`` and are never
pooled; reference values are the user-verified ones in ``replay_reference_values.json``.

``--confirm``: orientations a person confirmed for trials whose contrast the agent could not
match to the protocol's arms, as ``{"<NCT>": {"orientation": "same" | "reversed",
"by": "<name>"}}``.

Writes ``e5_agreement_<label>.md`` and ``.json`` to ``--out`` (default ``eval/results``; on
Hellbender use a folder under ``runs/``, never a tracked folder). Aggregates only, no data.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from agentic_tte.agents.concordance import (  # noqa: E402
    SENSITIVITY,
    Emulation,
    Reference,
    agree,
    sensitivity_emulations,
    summarize,
    to_markdown,
)

EVAL = ROOT / "eval"
REF = EVAL / "reference"


def references() -> dict[str, Reference]:
    vals = json.loads((REF / "replay_reference_values.json").read_text(encoding="utf-8"))
    return {v["nct_id"]: Reference.model_validate(v) for v in vals["values"]
            if v.get("s2") == "pass" and v.get("value") is not None}  # fmt: skip


def sets(refs: dict[str, Reference]) -> dict[str, list[str]]:
    """Set name -> NCT IDs with a verified reference, in file order."""
    cand = json.loads((REF / "replay_selection.json").read_text(encoding="utf-8"))["candidates"]
    rules = [("Core set (primary agreement set)", lambda c: c.get("core")),
             ("Breadth set (secondary, exploratory)", lambda c: c.get("breadth_agreement")),
             ("Secondary agreement set (S7)", lambda c: c["status"] == "secondary"),
             ("Dynamic strategies (S5, exploratory)",
              lambda c: c["status"] == "exploratory" and c.get("failed") == "S5")]
    out = {}
    for name, rule in rules:
        ids = [c["nct_id"] for c in cand if rule(c) and c["nct_id"] in refs]
        if ids:
            out[name] = ids
    return out


def main(argv: list[str]) -> int:
    args = [a for a in argv if not a.startswith("--")]
    confirm = {}
    if "--confirm" in argv:
        path = Path(argv[argv.index("--confirm") + 1])
        args.remove(str(argv[argv.index("--confirm") + 1]))
        confirm = json.loads(path.read_text(encoding="utf-8"))
    dest = EVAL / "results"
    if "--out" in argv:  # on Hellbender, a folder under runs/ (HELLBENDER.md sync rule 4)
        dest = Path(argv[argv.index("--out") + 1])
        args.remove(str(argv[argv.index("--out") + 1]))
    if len(args) != 1:
        print(__doc__)
        return 2
    run = Path(args[0])
    refs = references()
    scored = {}
    sens: dict[str, dict] = {v: {} for v in SENSITIVITY}  # item 37: variant -> set -> rows
    any_sens = False
    for name, ids in sets(refs).items():
        rows = []
        variants: dict[str, list] = {v: [] for v in SENSITIVITY}
        for nct in ids:
            path = run / nct / "result.json"
            emu = (Emulation.model_validate_json(path.read_text(encoding="utf-8"))
                   if path.exists() else None)  # fmt: skip
            ok = (confirm.get(nct) or {}).get("orientation")
            rows.append(agree(refs[nct], emu, confirmed=ok))
            sp = run / nct / "sensitivity" / "sensitivity.json"
            any_sens |= sp.exists()
            sj = json.loads(sp.read_text(encoding="utf-8")) if sp.exists() else None
            for v, e in sensitivity_emulations(emu, sj).items():
                variants[v].append(agree(refs[nct], e, confirmed=ok))
        scored[name] = rows
        for v in SENSITIVITY:
            sens[v][name] = variants[v]
    label = run.name
    out = dest
    out.mkdir(parents=True, exist_ok=True)
    md = to_markdown(scored, run=run.as_posix())
    if any_sens:  # SCORING.md item 37: the same rules, beside the primary, never instead of it
        md += ("\n# Sensitivity analyses (SCORING.md item 37)\n\nSecondary and pre-specified; "
               "the primary above stays the scored result. Overlap weights estimate the "
               "average effect in the overlap population (ATO), not the ATE.\n")
        for v, by_set in sens.items():
            md += "\n" + to_markdown(by_set, run=run.as_posix()).replace(
                "# Agreement with the trials (eval/SCORING.md R4)", f"## {v}").replace(
                "\n## ", "\n### ")
    (out / f"e5_agreement_{label}.md").write_text(md, encoding="utf-8")
    (out / f"e5_agreement_{label}.json").write_text(json.dumps(
        {name: {"summary": summarize(name, rows).model_dump(mode="json"),
                "trials": [r.model_dump(mode="json") for r in rows]}
         for name, rows in scored.items()}
        | ({"sensitivity": {v: {name: {"summary": summarize(name, rows).model_dump(mode="json"),
                                       "trials": [r.model_dump(mode="json") for r in rows]}
                                for name, rows in by_set.items()}
                            for v, by_set in sens.items()}} if any_sens else {}),
        indent=2), encoding="utf-8")  # fmt: skip
    sys.stdout.reconfigure(encoding="utf-8")  # τ and dashes on a Windows console
    print(md)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
