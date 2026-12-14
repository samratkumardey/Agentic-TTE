"""SCORING.md item 38: the autonomous and secondary arms compared, paired, by exact McNemar on
standardized-difference agreement, on the trials in both agreement sets.

    uv run python eval/compare_arms.py <e5_A.json> <e5_B.json> [--rulebook-run runs/<B>]
                                       [--set core|breadth] [--out DIR]

The two inputs are ``eval/score_concordance.py`` outputs (``e5_agreement_<label>.json``), arm A
first. ``--rulebook-run``: the secondary arm's run folder, to report the flagged items, the
user's answers and the time from each pause to its answer, per trial. Writes
``arms_<A>_vs_<B>.md`` and ``.json`` to ``--out`` (default ``eval/results``; on Hellbender use
a folder under ``runs/``). Aggregates only, no data.

``--set breadth``: SCORING.md item 39's held-out test, v1 against v2 on the breadth set by the
same paired test (default ``core``, item 38).
"""

from __future__ import annotations

import json
import re
import sys
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from agentic_tte.agents.concordance import (  # noqa: E402
    TrialAgreement,
    compare_arms,
    comparison_markdown,
)

STAMP = re.compile(r"rulebook_(?P<stage>.+)_(?P<at>\d{8}T\d{6})_flags\.json$")


def effort(run: Path) -> dict[str, dict]:
    """Per trial: flagged items, answers given, and hours from each pause (the flags file's
    modification time, kept by the rename) to its answer (the stamp in the file name)."""
    out = {}
    for trial in sorted(p for p in run.iterdir() if p.is_dir()):
        flags = answers = 0
        hours = 0.0
        for f in trial.glob("rulebook_*_flags.json"):
            m = STAMP.search(f.name)
            if not m:
                continue
            flags += len(json.loads(f.read_text(encoding="utf-8")))
            r = f.with_name(f.name.replace("_flags.json", "_reasons.json"))
            if r.exists():
                answers += sum(bool(v) for v in json.loads(r.read_text(encoding="utf-8")).values())
            at = datetime.strptime(m["at"], "%Y%m%dT%H%M%S").replace(tzinfo=UTC)
            hours += max(0.0, (at.timestamp() - f.stat().st_mtime) / 3600)
        if flags:
            out[trial.name] = {"flags": flags, "answers": answers, "hours": round(hours, 1)}
    return out


def _opt(argv: list[str], name: str) -> str | None:
    if name not in argv:
        return None
    i = argv.index(name)
    val = argv[i + 1]
    del argv[i:i + 2]
    return val


def main(argv: list[str]) -> int:
    argv = list(argv)
    rb = _opt(argv, "--rulebook-run")
    out = Path(_opt(argv, "--out") or ROOT / "eval" / "results")
    which = (_opt(argv, "--set") or "core").lower()
    if which not in ("core", "breadth"):
        print(__doc__)
        return 2
    if len(argv) != 2:
        print(__doc__)
        return 2
    pa, pb = map(Path, argv)
    ja, jb = (json.loads(p.read_text(encoding="utf-8")) for p in (pa, pb))
    la, lb = (p.stem.removeprefix("e5_agreement_") for p in (pa, pb))
    eff = effort(Path(rb)) if rb else None
    item = "39" if which == "breadth" else "38"
    md = [f"# Arm comparison: {la} vs {lb} (SCORING.md item {item})", "",
          "Primary result of each arm only; failures count as no agreement (item 33). "
          "Each set on its own, never pooled.", ""]
    res = {}
    for name in ja:
        if not name.lower().startswith(which) or name not in jb:  # one set, never pooled
            continue
        rows = [[TrialAgreement.model_validate(t) for t in j[name]["trials"]] for j in (ja, jb)]
        c = compare_arms(name, (la, lb), *rows)
        res[name] = c.model_dump(mode="json")
        md.append(comparison_markdown(c, eff))
    out.mkdir(parents=True, exist_ok=True)
    (out / f"arms_{la}_vs_{lb}.md").write_text("\n".join(md), encoding="utf-8")
    (out / f"arms_{la}_vs_{lb}.json").write_text(
        json.dumps({"comparisons": res, "effort": eff}, indent=2), encoding="utf-8")
    sys.stdout.reconfigure(encoding="utf-8")
    print("\n".join(md))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
