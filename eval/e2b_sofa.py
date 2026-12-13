"""E2 (b): our OMOP SOFA against MIT-LCP mimic-code's ``first_day_sofa``, for the first ICU stay
of every MIMIC-IV patient (SCORING item 39, B2; the user chose on 2026-12-13 to compute SOFA
from what OMOP records). A cohort check: no effect estimate is computed.

Ours (``omop.severity.sofa_sql``) takes the worst value of each component from 6 hours before ICU
admission to 24 hours after it, mimic-code's first-day window. Known differences, named before
the run: our cardiovascular score cannot use vasopressor doses (any vasopressor or inotrope
scores 3), our renal score has no urine output, our ventilation is procedureevents (E2 (a)),
and our Glasgow Coma Scale does not apply mimic-code's rule for intubated patients' verbal score.

Reported per component and for the total: patients compared, exact agreement, quadratic-
weighted kappa (components), mean difference (ours minus mimic-code), and for the total the
Pearson correlation and the share within 2 points. Counts only; small cells suppressed.

On Hellbender, after ``hpc/export_mimic_derived.sbatch`` (which now exports first_day_sofa):

    uv run python eval/e2b_sofa.py --db "$ATTE_OMOP_DIR/<cdm>.duckdb" \\
        --derived "$ATTE_MIMIC_DERIVED" -o runs/e2b
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from agentic_tte.omop.gate import suppress
from agentic_tte.omop.severity import SOFA_COMPONENTS, resolve, sofa_sql

ICU = 32037
PARTS = (*SOFA_COMPONENTS, "sofa")


def omop_sofa(con) -> pd.DataFrame:
    """person_id and each SOFA component and the total, at ICU admission + 24 h over 30 h."""
    tables = {r[0].lower() for r in con.execute(
        "SELECT table_name FROM information_schema.tables").fetchall()}  # fmt: skip
    sql = sofa_sql(resolve(con), person="i.person_id", t0="i.t0", hours=30,
                   descendants="concept_ancestor" in tables)  # fmt: skip
    cols = ", ".join(f"{sql[k]} AS {k}" for k in PARTS)
    return con.execute(f"""
WITH i AS (SELECT person_id, min(coalesce(visit_detail_start_datetime,
                  CAST(visit_detail_start_date AS TIMESTAMP))) + INTERVAL '24 hours' AS t0
           FROM visit_detail WHERE visit_detail_concept_id = {ICU} GROUP BY person_id)
SELECT i.person_id, {cols} FROM i ORDER BY i.person_id""").df()


def reference_sofa(derived: Path) -> pd.DataFrame:
    icu = pd.read_csv(derived / "icustay_detail.csv.gz", parse_dates=["icu_intime"])
    first = icu.sort_values(["subject_id", "icu_intime", "stay_id"]).groupby("subject_id").head(1)
    ref = pd.read_csv(derived / "first_day_sofa.csv.gz")
    r = first[["subject_id", "stay_id"]].merge(ref, on="stay_id", how="inner")
    return r.rename(columns={"subject_id": "person_id"})[["person_id", *PARTS]]


def weighted_kappa(x: np.ndarray, y: np.ndarray, k: int = 5) -> float | None:
    """Quadratic-weighted kappa for scores 0..k-1."""
    if len(x) == 0:
        return None
    o = np.zeros((k, k))
    for a, b in zip(x.astype(int), y.astype(int), strict=True):
        o[a, b] += 1
    w = np.array([[(i - j) ** 2 for j in range(k)] for i in range(k)]) / (k - 1) ** 2
    e = np.outer(o.sum(1), o.sum(0)) / o.sum()
    den = (w * e).sum()
    return None if den == 0 else float(1 - (w * o).sum() / den)


def compare(ours: pd.DataFrame, ref: pd.DataFrame) -> list[dict]:
    m = ours.merge(ref, on="person_id", suffixes=("_omop", "_ref"))
    rows = []
    for k in PARTS:
        x = m[f"{k}_omop"].fillna(0).to_numpy(float)
        y = m[f"{k}_ref"].fillna(0).to_numpy(float)
        d = x - y
        row = {"part": k, "compared": len(m), "exact": float((d == 0).mean()) if len(m) else None,
               "mean_difference": float(d.mean()) if len(m) else None,
               "ours_higher": int((d > 0).sum()), "ours_lower": int((d < 0).sum())}
        if k == "sofa":
            row["within_2"] = float((abs(d) <= 2).mean()) if len(m) else None
            row["pearson"] = float(np.corrcoef(x, y)[0, 1]) if len(m) > 2 else None
        else:
            row["weighted_kappa"] = weighted_kappa(np.clip(x, 0, 4), np.clip(y, 0, 4))
        rows.append(row)
    return rows


def public(rows: list[dict]) -> list[dict]:
    out = []
    for r in rows:
        p = dict(r)
        for k in ("compared", "ours_higher", "ours_lower"):
            p[k] = suppress(r[k]) if r[k] else 0
        for k in ("exact", "mean_difference", "within_2", "pearson", "weighted_kappa"):
            if p.get(k) is not None:
                p[k] = round(p[k], 3)
        out.append(p)
    return out


def to_markdown(rows: list[dict]) -> str:
    lines = ["## E2 (b): OMOP SOFA vs mimic-code first_day_sofa", "",
             "First ICU stay per patient; worst values from 6 h before to 24 h after ICU "
             "admission. Counts below 11 suppressed.", "",
             "| Part | Compared | Exact | Weighted kappa | Mean difference (ours - ref) | "
             "Ours higher | Ours lower |", "|---|---|---|---|---|---|---|"]  # fmt: skip
    for r in public(rows):
        kappa = r.get("weighted_kappa", "–")
        lines.append(f"| {r['part']} | {r['compared']} | {r['exact']} | {kappa} | "
                     f"{r['mean_difference']} | {r['ours_higher']} | {r['ours_lower']} |")
    tot = next(r for r in public(rows) if r["part"] == "sofa")
    lines += ["", f"Total: Pearson r = {tot['pearson']}, within 2 points "
                  f"{tot['within_2']}."]  # fmt: skip
    return "\n".join(lines) + "\n"


def main() -> None:
    import duckdb

    a = sys.argv[1:]
    db, derived = Path(a[a.index("--db") + 1]), Path(a[a.index("--derived") + 1])
    out = Path(a[a.index("-o") + 1])
    con = duckdb.connect(str(db), read_only=True)
    out.mkdir(parents=True, exist_ok=True)
    try:
        rows = compare(omop_sofa(con), reference_sofa(derived))
    finally:
        con.close()
    md = to_markdown(rows)
    (out / "e2b_sofa.md").write_text(md, encoding="utf-8")
    (out / "e2b_sofa.json").write_text(json.dumps(public(rows), indent=2), "utf-8")
    sys.stdout.reconfigure(encoding="utf-8")
    print(md)


if __name__ == "__main__":
    main()
