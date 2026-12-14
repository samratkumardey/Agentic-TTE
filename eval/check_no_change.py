"""SCORING item 41: the check that the crash fixes changed nothing else.

    uv run python eval/check_no_change.py runs/<frozen label> runs/<fixed label>

For each trial with a run in either folder: a trial the frozen version finished must have the
same status, stop reason and analysis aggregates in the fixed version ("same"); a trial the frozen
version crashed on (no ``result.json``) is listed as "crashed before" with its new status, and
is scored apart. Prints statuses and which fields differ, never an estimate. Exits 1 if any
finished trial differs.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path


def _load(path: Path) -> dict | None:
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None


def _diff(a, b, at: str = "") -> list[str]:
    """Paths where two JSON values differ."""
    if isinstance(a, dict) and isinstance(b, dict):
        return [p for k in sorted(set(a) | set(b))
                for p in _diff(a.get(k), b.get(k), f"{at}.{k}" if at else k)]  # fmt: skip
    if isinstance(a, list) and isinstance(b, list) and len(a) == len(b):
        return [p for i, (x, y) in enumerate(zip(a, b, strict=True))
                for p in _diff(x, y, f"{at}[{i}]")]  # fmt: skip
    return [] if a == b else [at or "(value)"]


def check(frozen: Path, fixed: Path) -> tuple[list[str], int]:
    lines, bad = [], 0
    trials = sorted({p.name for d in (frozen, fixed) if d.exists()
                     for p in d.glob("NCT*") if p.is_dir()})  # fmt: skip
    for t in trials:
        a, b = _load(frozen / t / "result.json"), _load(fixed / t / "result.json")
        if a is None:
            now = b["status"] if b else "no result again"
            done = " (analysed)" if b and b.get("analysis") else ""
            lines.append(f"{t}  crashed before; now {now}{done}")
            continue
        if b is None:
            bad += 1
            lines.append(f"{t}  DIFFERS: finished before ({a['status']}), no result now")
            continue
        keys = [k for k in ("status", "stop_reason", "treatment", "comparator", "analysis")
                if _diff(a.get(k), b.get(k))]
        if keys == ["stop_reason"] and not a.get("stop_reason"):
            lines.append(f"{t}  same ({a['status']}); stop reason now recorded (F3): "
                         f"{b.get('stop_reason')}")
        elif keys:
            bad += 1
            where = [p for k in keys for p in _diff(a.get(k), b.get(k), k)][:8]
            lines.append(f"{t}  DIFFERS in {', '.join(where)}")
        else:
            lines.append(f"{t}  same ({a['status']})")
    return lines, bad


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print(__doc__)
        return 2
    lines, bad = check(Path(argv[0]), Path(argv[1]))
    print("\n".join(lines))
    print(f"[atte] {bad} finished trial(s) differ" if bad
          else "[atte] OK: no finished trial differs")
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
