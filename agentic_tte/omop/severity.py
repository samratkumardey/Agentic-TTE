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
- sofa: SOFA at time zero from what OMOP records (``sofa_sql``; the user's decision of
  2026-12-13, SCORING item 39): the worst value of each component in the 24 h before time zero,
  scored as in mimic-code (PaO2 from arterial samples only: an arterial-blood code, or a
  blood code with a same-time sample-type record reading "art…"; mean arterial pressure
  invasive or non-invasive; a Glasgow Coma Scale whose verbal score reads "…-ETT", a patient
  with a breathing tube, taken as normal, 15), except that the cardiovascular score cannot
  be graded by vasopressor dose (OMOP keeps no infusion rate: any vasopressor or inotrope
  running scores 3, otherwise a mean arterial pressure below 70 mmHg scores 1) and the renal
  score uses creatinine only (no urine output). A component with no value scores 0, as in
  mimic-code. Checked against mimic-code's ``first_day_sofa`` by ``eval/e2b_sofa.py``.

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
           "creatinine", "sofa"]  # fmt: skip
TIME_VARYING = ["vasopressor", "ventilation", "lactate", "creatinine"]
# SOFA's measurements (LOINC; an item needs at least one of its codes in the vocabulary). The
# Glasgow Coma Scale is its total, or the sum of its three parts charted at the same time.
SOFA_CODES: dict[str, tuple[tuple[str, ...], str]] = {
    "sofa_pao2": (("2703-7",), "oxygen"),
    # pO2 in blood with no specimen in the code: arterial only when the sample says so
    "sofa_pao2_blood": (("11556-8",), "oxygen"),
    "sofa_fio2": (("3150-0", "19994-3", "19996-8"), "oxygen"),
    "sofa_platelets": (("777-3", "26515-7", "778-1"), "platelet"),
    "sofa_bilirubin": (("1975-2",), "bilirubin"),
    "sofa_map": (("8478-0", "76536-2"), "pressure"),  # invasive and non-invasive
    "sofa_gcs": (("9269-2",), "glasgow"),
    "sofa_gcs_eye": (("9267-6",), "glasgow"),
    "sofa_gcs_verbal": (("9270-0",), "glasgow"),
    "sofa_gcs_motor": (("9268-4",), "glasgow"),
}
# A blood-gas sample's type is its own record at the same time; arterial values start "art"
# (MIMIC-IV: "ART."), as mimic-code's blood-gas table reads it.
SPECIMEN_ARTERIAL = "art"
# A verbal score charted as not testable because of a breathing tube ("No Response-ETT" in
# MIMIC-IV): mimic-code then takes the Glasgow Coma Scale as normal (15).
INTUBATED_VERBAL = "-ett"
SOFA_COMPONENTS = ("respiration", "coagulation", "liver", "cardiovascular", "cns", "renal")


class SeverityItem(BaseModel):
    domain: str
    concept_ids: list[int]
    descendants: bool = False
    note: str = ""


class SeveritySet(BaseModel):
    """The resolved concepts (no connection needed afterwards: the compiler takes this)."""

    rules: str = "severity-v1"
    items: dict[str, SeverityItem]


def resolve(con, *, sofa: bool = True) -> SeveritySet:
    """Concept IDs for every item, from the vocabulary; raises if any is missing or misnamed.
    ``sofa=False`` leaves SOFA's measurements out (tests of the other items)."""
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
    for name, (codes, must) in (SOFA_CODES.items() if sofa else ()):
        marks = ", ".join("?" * len(codes))
        rows = con.execute(f"SELECT concept_id, concept_name, concept_code FROM concept "
                           f"WHERE vocabulary_id = 'LOINC' AND concept_code IN ({marks})",
                           list(codes)).fetchall()  # fmt: skip
        bad = [r[1] for r in rows if must not in r[1].lower()]
        if bad:
            raise ValueError(f"severity '{name}': {bad} do not name {must!r}")
        if rows:
            items[name] = SeverityItem(domain="Measurement",
                                       concept_ids=sorted(int(r[0]) for r in rows),
                                       note="; ".join(f"LOINC {r[2]} {r[1]}" for r in rows))
    gcs = "sofa_gcs" in items or all(f"sofa_gcs_{k}" in items for k in ("eye", "verbal", "motor"))
    pao2 = "sofa_pao2" in items or "sofa_pao2_blood" in items
    need = ([] if pao2 else ["sofa_pao2"]) + [
        n for n in ("sofa_fio2", "sofa_platelets", "sofa_bilirubin", "sofa_map")
            if n not in items] + ([] if gcs else ["sofa_gcs"])  # fmt: skip
    if need and sofa:
        raise ValueError(f"SOFA: no LOINC concept for {', '.join(need)} in the vocabulary")
    return SeveritySet(items=items)


def _in(col: str, item: SeverityItem, descendants: bool) -> str:
    ids = ", ".join(str(i) for i in sorted(set(item.concept_ids)))
    if not (item.descendants or descendants):
        return f"{col} IN ({ids})"
    return (f"({col} IN ({ids}) OR {col} IN (SELECT descendant_concept_id FROM concept_ancestor "
            f"WHERE ancestor_concept_id IN ({ids})))")


def sofa_sql(sev: SeveritySet, *, person: str = "c.person_id", t0: str = "c.t0",
             hours: float = LOOKBACK_HOURS, descendants: bool = True) -> dict[str, str]:
    """SQL for each SOFA component and the total ("sofa") over the ``hours`` before ``t0``."""
    it = sev.items
    win = f"INTERVAL '{round(hours * 3600)} seconds'"
    mt = "coalesce(r.measurement_datetime, CAST(r.measurement_date AS TIMESTAMP))"

    def agg(fn: str, name: str) -> str:
        return (f"(SELECT {fn}(r.value_as_number) FROM measurement r WHERE r.person_id = "
                f"{person} AND {_in('r.measurement_concept_id', it[name], descendants)} AND "
                f"{mt} <= {t0} AND {mt} >= {t0} - {win} AND r.value_as_number IS NOT NULL)")

    dt = mt.replace("r.", "d.")
    fio2 = ("(SELECT CASE WHEN d.value_as_number > 1 THEN d.value_as_number / 100.0 ELSE "
            f"d.value_as_number END FROM measurement d WHERE d.person_id = r.person_id AND "
            f"{_in('d.measurement_concept_id', it['sofa_fio2'], descendants)} AND {dt} <= {mt} "
            f"AND {dt} >= {mt} - INTERVAL '14400 seconds' AND d.value_as_number > 0 "
            f"ORDER BY {dt} DESC LIMIT 1)")  # fmt: skip
    arterial = []  # PaO2: an arterial code, or a blood code whose sample says arterial
    if "sofa_pao2" in it:
        arterial.append(_in("r.measurement_concept_id", it["sofa_pao2"], descendants))
    if "sofa_pao2_blood" in it:
        arterial.append(
            f"({_in('r.measurement_concept_id', it['sofa_pao2_blood'], descendants)} AND "
            "EXISTS (SELECT 1 FROM measurement s WHERE s.person_id = r.person_id AND "
            "s.measurement_datetime = r.measurement_datetime AND "
            f"lower(trim(s.value_source_value)) LIKE '{SPECIMEN_ARTERIAL}%'))")
    pf = (f"(SELECT min(r.value_as_number / {fio2}) FROM measurement r WHERE r.person_id = "
          f"{person} AND ({' OR '.join(arterial)}) AND "
          f"{mt} <= {t0} AND {mt} >= {t0} - {win} AND r.value_as_number IS NOT NULL)")
    pt = "coalesce(r.procedure_datetime, CAST(r.procedure_date AS TIMESTAMP))"
    vent = (f"EXISTS (SELECT 1 FROM procedure_occurrence r WHERE r.person_id = {person} AND "
            f"{_in('r.procedure_concept_id', it['ventilation'], descendants)} AND {pt} <= {t0} "
            f"AND {pt} >= {t0} - {win})")
    xt = "coalesce(r.drug_exposure_start_datetime, CAST(r.drug_exposure_start_date AS TIMESTAMP))"
    vaso = (f"EXISTS (SELECT 1 FROM drug_exposure r WHERE r.person_id = {person} AND "
            f"{_in('r.drug_concept_id', it['vasopressor'], descendants)} AND {xt} <= {t0} AND "
            f"coalesce(r.drug_exposure_end_datetime, {xt}) >= {t0} - {win})")
    gcs_parts = []
    if "sofa_gcs" in it:
        gcs_parts.append(agg("min", "sofa_gcs"))
    if all(f"sofa_gcs_{k}" in it for k in ("eye", "verbal", "motor")):
        ett = f"lower(coalesce(v.value_source_value, '')) LIKE '%{INTUBATED_VERBAL}%'"

        def part(k: str, a: str) -> str:
            t = mt.replace("r.", f"{a}.")
            known = f"{a}.value_as_number IS NOT NULL" + (f" OR {ett}" if a == "v" else "")
            return (f"measurement {a} ON {a}.person_id = r.person_id AND "
                    f"{_in(f'{a}.measurement_concept_id', it[f'sofa_gcs_{k}'], descendants)} "
                    f"AND {t} = {mt} AND ({known})")
        gcs_parts.append(  # intubated: the scale is taken as normal (15), as in mimic-code
            f"(SELECT min(CASE WHEN {ett} THEN 15 ELSE "
            f"r.value_as_number + v.value_as_number + m.value_as_number END) "
            f"FROM measurement r JOIN {part('verbal', 'v')} JOIN {part('motor', 'm')} "
            f"WHERE r.person_id = {person} AND "
            f"{_in('r.measurement_concept_id', it['sofa_gcs_eye'], descendants)} AND "
            f"{mt} <= {t0} AND {mt} >= {t0} - {win} AND r.value_as_number IS NOT NULL)")
    gcs = gcs_parts[0] if len(gcs_parts) == 1 else f"least({', '.join(gcs_parts)})"

    def grade(x: str, cuts: list[tuple[str, int]]) -> str:
        whens = " ".join(f"WHEN {x} {c} THEN {g}" for c, g in cuts)
        return f"(CASE {whens} ELSE 0 END)"

    out = {
        "respiration": (f"(CASE WHEN {pf} < 100 AND {vent} THEN 4 WHEN {pf} < 200 AND {vent} "
                        f"THEN 3 WHEN {pf} < 300 THEN 2 WHEN {pf} < 400 THEN 1 ELSE 0 END)"),
        "coagulation": grade(agg("min", "sofa_platelets"),
                             [("< 20", 4), ("< 50", 3), ("< 100", 2), ("< 150", 1)]),
        "liver": grade(agg("max", "sofa_bilirubin"),
                       [(">= 12", 4), (">= 6", 3), (">= 2", 2), (">= 1.2", 1)]),
        "cardiovascular": (f"(CASE WHEN {vaso} THEN 3 WHEN {agg('min', 'sofa_map')} < 70 "
                           "THEN 1 ELSE 0 END)"),
        "cns": grade(gcs, [("< 6", 4), ("< 10", 3), ("< 13", 2), ("< 15", 1)]),
        "renal": grade(agg("max", "creatinine"),
                       [(">= 5", 4), (">= 3.5", 3), (">= 2", 2), (">= 1.2", 1)]),
    }  # fmt: skip
    out["sofa"] = "(" + " + ".join(out[k] for k in SOFA_COMPONENTS) + ")"
    return out


# --- organ failure as an outcome event (compiler-v2, SCORING item 39) -------------------------

# SOFA's cut-offs per organ score (1 to 4), as in ``sofa_sql``.
_ORGAN_CUTS = {
    "coagulation": ("sofa_platelets", "<", {1: 150, 2: 100, 3: 50, 4: 20}),
    "liver": ("sofa_bilirubin", ">=", {1: 1.2, 2: 2, 3: 6, 4: 12}),
    "renal": ("creatinine", ">=", {1: 1.2, 2: 2, 3: 3.5, 4: 5}),
}
_GCS_CUTS = {1: 15, 2: 13, 3: 10, 4: 6}
_PF_CUTS = {1: 400, 2: 300, 3: 200, 4: 100}


def organ_failure_sql(sev: SeveritySet, k: int, *, person: str = "c.person_id",
                      t0: str = "c.t0", descendants: bool = True) -> str:
    """SQL for the first time after ``t0`` at which any SOFA organ score reaches ``k`` (1 to 4):
    the first record after time zero that meets that organ's cut-off for score ``k`` (a
    window's worst value reaches ``k`` exactly when one of its records does). Respiration needs
    a PaO2/FiO2 pair, and for 3 and 4 invasive ventilation in the 24 h before the PaO2. The
    cardiovascular score, without doses, reaches 1 by a mean arterial pressure below 70 and 1
    to 3 by any vasopressor running after time zero (at its start, or one minute after time
    zero for one already running); it never reaches 4. NULL when no organ reaches ``k``."""
    if k not in _PF_CUTS:
        raise ValueError(f"an organ score threshold is 1 to 4, not {k}")
    it = sev.items
    mt = "coalesce(r.measurement_datetime, CAST(r.measurement_date AS TIMESTAMP))"
    after = f"{mt} > {t0}"
    parts = []
    for item, op, cuts in _ORGAN_CUTS.values():
        parts.append(f"(SELECT min({mt}) FROM measurement r WHERE r.person_id = {person} AND "
                     f"{_in('r.measurement_concept_id', it[item], descendants)} AND {after} "
                     f"AND r.value_as_number {op} {cuts[k]})")
    # respiration: each arterial PaO2 with the nearest FiO2 in the 4 h before it
    dt = mt.replace("r.", "d.")
    fio2 = ("(SELECT CASE WHEN d.value_as_number > 1 THEN d.value_as_number / 100.0 ELSE "
            f"d.value_as_number END FROM measurement d WHERE d.person_id = r.person_id AND "
            f"{_in('d.measurement_concept_id', it['sofa_fio2'], descendants)} AND {dt} <= {mt} "
            f"AND {dt} >= {mt} - INTERVAL '14400 seconds' AND d.value_as_number > 0 "
            f"ORDER BY {dt} DESC LIMIT 1)")  # fmt: skip
    arterial = []
    if "sofa_pao2" in it:
        arterial.append(_in("r.measurement_concept_id", it["sofa_pao2"], descendants))
    if "sofa_pao2_blood" in it:
        arterial.append(
            f"({_in('r.measurement_concept_id', it['sofa_pao2_blood'], descendants)} AND "
            "EXISTS (SELECT 1 FROM measurement s WHERE s.person_id = r.person_id AND "
            "s.measurement_datetime = r.measurement_datetime AND "
            f"lower(trim(s.value_source_value)) LIKE '{SPECIMEN_ARTERIAL}%'))")
    pt = "coalesce(p.procedure_datetime, CAST(p.procedure_date AS TIMESTAMP))"
    vent = (f" AND EXISTS (SELECT 1 FROM procedure_occurrence p WHERE p.person_id = r.person_id "
            f"AND {_in('p.procedure_concept_id', it['ventilation'], descendants)} AND "
            f"{pt} <= {mt} AND {pt} >= {mt} - INTERVAL '86400 seconds')") if k >= 3 else ""
    parts.append(f"(SELECT min({mt}) FROM measurement r WHERE r.person_id = {person} AND "
                 f"({' OR '.join(arterial)}) AND {after} AND r.value_as_number IS NOT NULL AND "
                 f"r.value_as_number / {fio2} < {_PF_CUTS[k]}{vent})")
    # central nervous system: the total, or the three parts charted together (intubated: 15)
    if "sofa_gcs" in it:
        parts.append(f"(SELECT min({mt}) FROM measurement r WHERE r.person_id = {person} AND "
                     f"{_in('r.measurement_concept_id', it['sofa_gcs'], descendants)} AND "
                     f"{after} AND r.value_as_number < {_GCS_CUTS[k]})")
    if all(f"sofa_gcs_{x}" in it for x in ("eye", "verbal", "motor")):
        ett = f"lower(coalesce(v.value_source_value, '')) LIKE '%{INTUBATED_VERBAL}%'"

        def join(x: str, a: str) -> str:
            t = mt.replace("r.", f"{a}.")
            known = f"{a}.value_as_number IS NOT NULL" + (f" OR {ett}" if a == "v" else "")
            return (f"measurement {a} ON {a}.person_id = r.person_id AND "
                    f"{_in(f'{a}.measurement_concept_id', it[f'sofa_gcs_{x}'], descendants)} "
                    f"AND {t} = {mt} AND ({known})")
        parts.append(
            f"(SELECT min({mt}) FROM measurement r JOIN {join('verbal', 'v')} "
            f"JOIN {join('motor', 'm')} WHERE r.person_id = {person} AND "
            f"{_in('r.measurement_concept_id', it['sofa_gcs_eye'], descendants)} AND {after} "
            f"AND r.value_as_number IS NOT NULL AND (CASE WHEN {ett} THEN 15 ELSE "
            f"r.value_as_number + v.value_as_number + m.value_as_number END) < {_GCS_CUTS[k]})")
    # cardiovascular, without doses
    if k <= 3:
        xt = ("coalesce(r.drug_exposure_start_datetime, "
              "CAST(r.drug_exposure_start_date AS TIMESTAMP))")
        parts.append(f"(SELECT min(greatest({xt}, {t0} + INTERVAL '60 seconds')) FROM "
                     f"drug_exposure r WHERE r.person_id = {person} AND "
                     f"{_in('r.drug_concept_id', it['vasopressor'], descendants)} AND "
                     f"coalesce(r.drug_exposure_end_datetime, {xt}) > {t0})")
    if k == 1:
        parts.append(f"(SELECT min({mt}) FROM measurement r WHERE r.person_id = {person} AND "
                     f"{_in('r.measurement_concept_id', it['sofa_map'], descendants)} AND "
                     f"{after} AND r.value_as_number < 70)")
    return f"least({', '.join(parts)})"
