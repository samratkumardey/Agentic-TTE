"""The standard severity covariates of pipeline v2 (SCORING item 39, B2).

Every v2 trial adds the same set to the Clinician's confounders, read at time zero; the
time-varying ones are also read through the grace period for B1's censoring weights (weights
only, never eligibility). Concepts come from the vocabulary by code (LOINC, ATC) or, for the one
hand-chosen concept, by ID with its name checked, as CLAUDE.md asks; ``resolve`` fails loudly
if any is missing or misnamed.

- age, female: at time zero, from the person table;
- emergency_admission: the latest hospital admission (inpatient visit 9201, or emergency room
  and inpatient visit 262) starting at or before time zero is not elective
  (``visit_source_value``);
- vasopressor: a vasopressor running in the 24 h before time zero (drug_exposure; ATC C01CA and
  H01BA01 with their descendants);
- ventilation: invasive ventilation started in the 24 h before time zero (procedure_occurrence;
  the concept E2 (a) validated);
- lactate, creatinine: the latest value in the 24 h before time zero (measurement; LOINC);
- sofa: SOFA at time zero, not built yet (SCORING item 39's build log).

Admission type is MIMIC-IV's ``admission_type``, kept by our ETL in the hospital visit's
``visit_source_value``; another OMOP source records it differently, and the column is then
missing (handled as any missing value).
"""

from __future__ import annotations

from pydantic import BaseModel

# item -> (domain, vocabulary, codes, include descendants, name the concept must contain)
CODES: dict[str, tuple[str, str, tuple[str, ...], bool, str]] = {
    "vasopressor": ("Drug", "ATC", ("C01CA", "H01BA01"), True, ""),
    "lactate": ("Measurement", "LOINC", ("32693-4", "2524-7"), False, "lactate"),
    "creatinine": ("Measurement", "LOINC", ("2160-0",), False, "creatinine"),
}
# Invasive ventilation: the reviewed procedureevents concept E2 (a) validated (item 17-22).
VENTILATION = (37158404, "ventilation")
LOOKBACK_HOURS = 24
ELECTIVE = ("elective", "same day")  # admission_type values that are planned admissions
COLUMNS = ["age", "female", "emergency_admission", "vasopressor", "ventilation", "lactate",
           "creatinine"]  # fmt: skip
TIME_VARYING = ["vasopressor", "ventilation", "lactate", "creatinine"]


class SeverityItem(BaseModel):
    domain: str
    concept_ids: list[int]
    descendants: bool = False
    note: str = ""


class SeveritySet(BaseModel):
    """The resolved concepts (no connection needed afterwards: the compiler takes this)."""

    rules: str = "severity-v1"
    items: dict[str, SeverityItem]


def resolve(con) -> SeveritySet:
    """Concept IDs for every item, from the vocabulary; raises if any is missing or misnamed."""
    items: dict[str, SeverityItem] = {}
    for name, (domain, vocab, codes, desc, must) in CODES.items():
        marks = ", ".join("?" * len(codes))
        rows = con.execute(f"SELECT concept_id, concept_name, concept_code FROM concept "
                           f"WHERE vocabulary_id = ? AND concept_code IN ({marks})",
                           [vocab, *codes]).fetchall()  # fmt: skip
        found = {r[2]: (int(r[0]), r[1]) for r in rows}
        missing = [c for c in codes if c not in found]
        if missing:
            raise ValueError(f"severity '{name}': {vocab} {', '.join(missing)} not in the "
                             "vocabulary")  # fmt: skip
        bad = [n for _, n in found.values() if must and must not in n.lower()]
        if bad:
            raise ValueError(f"severity '{name}': {bad} do not name {must!r}")
        items[name] = SeverityItem(domain=domain, concept_ids=sorted(i for i, _ in found.values()),
                                   descendants=desc,
                                   note="; ".join(f"{vocab} {c} {found[c][1]}" for c in codes))
    cid, must = VENTILATION
    row = con.execute("SELECT concept_name FROM concept WHERE concept_id = ?", [cid]).fetchone()
    if row is None or must not in row[0].lower():
        raise ValueError(f"severity 'ventilation': concept {cid} is "
                         f"{row[0] if row else 'missing'!r}, not {must!r}")
    items["ventilation"] = SeverityItem(domain="Procedure", concept_ids=[cid],
                                        note=f"{cid} {row[0]} (E2 (a))")  # fmt: skip
    return SeveritySet(items=items)
