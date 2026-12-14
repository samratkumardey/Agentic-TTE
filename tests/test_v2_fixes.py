"""Item 39 core-development fixes (2026-12-13): organ failure by SOFA as an outcome event, two
more death words, and stabilised imputation draws; all v2 only, v1 unchanged."""

import warnings

import numpy as np
import pandas as pd
import pytest

from agentic_tte.agents.autonomy import _v2_spec, composite_parts, sofa_threshold
from agentic_tte.omop.compiler import (
    CompileError,
    CompileSpec,
    EventDef,
    OutcomeSpec,
    _death_only,
    compile_protocol,
)
from agentic_tte.omop.severity import organ_failure_sql, resolve
from agentic_tte.protocol import ConceptRef
from agentic_tte.stats import sensitivity as sens
from tests.test_e2b_sofa import INTIME, _db
from tests.test_severity import _protocol

H = pd.Timedelta(hours=1)


def _first(con, k):
    sql = organ_failure_sql(resolve(con), k)
    return con.execute(
        f"SELECT c.person_id, {sql} AS t FROM (SELECT DISTINCT person_id, "
        "visit_detail_start_datetime AS t0 FROM visit_detail) c ORDER BY 1").df() \
        .set_index("person_id")["t"]  # fmt: skip


def test_organ_failure_by_hand():
    con, t = _db(), INTIME + 12 * H  # follow-up starts at ICU admission; records 12 h later
    k3 = _first(con, 3)
    # person 1: platelets 40, P/F 160 on a ventilator, creatinine 4, GCS 6, vasopressor
    assert k3[1] == t
    # 2: nothing reaches 3; 4: P/F 120 but not ventilated; 5: venous sample not read
    assert k3[[2, 3, 4, 5, 6]].isna().all()
    k2 = _first(con, 2)
    assert k2[4] == t and pd.isna(k2[5]) and pd.isna(k2[2])
    k1 = _first(con, 1)
    assert k1[2] == t and k1[5] == t  # mean arterial pressure below 70 (cuff for person 5)
    assert pd.isna(k1[3])  # 3's only record is before time zero
    assert pd.isna(k1[6])  # intubated: GCS taken as 15
    assert pd.isna(_first(con, 4)[1])  # nothing reaches 4 (P/F 160, creatinine 4)
    with pytest.raises(ValueError):
        organ_failure_sql(resolve(con), 5)


def test_sofa_threshold_and_composite_spec():
    assert sofa_threshold("organ failure defined as a SOFA score of 3 or 4") == 3
    assert sofa_threshold("SOFA > 2") == 3 and sofa_threshold("SOFA >= 2") == 2
    assert sofa_threshold("increase in SOFA score") is None
    assert sofa_threshold("total SOFA of 10") is None
    assert sofa_threshold("persistent organ dysfunction") is None
    name = ("Composite of Day 28 mortality and/or patients with at least one organ failure "
            "defined as a SOFA score of 3 or 4")
    p = _protocol()
    p.outcomes[0] = p.outcomes[0].model_copy(update={"name": name, "concept": None,
                                                    "primary": True})  # fmt: skip
    assert composite_parts(name) is not None
    notes: list[str] = []
    out = _v2_spec(p, {}, notes)
    assert out["outcome"] == {"events": [], "death": True, "sofa_organ": 3,
                              "note": out["outcome"]["note"]}  # fmt: skip
    assert any("as the first of its 2 components" in n for n in notes)


def test_organ_failure_compiles_only_with_the_severity_set():
    from tests.test_e2b_sofa import CODES
    from tests.test_severity import _db as frame_db

    con = frame_db()
    con.execute("ALTER TABLE measurement ADD COLUMN IF NOT EXISTS value_source_value VARCHAR")
    con.execute("INSERT INTO concept SELECT * FROM (VALUES " + ", ".join(
        f"({i}, '{n}', '{v}', '{c}')" for i, (n, v, c) in CODES.items()
        if v == "LOINC" and c not in ("32693-4", "2524-7", "2160-0")) + ")")  # fmt: skip
    outcome = OutcomeSpec(events=[], death=True, sofa_organ=3)
    tz = EventDef(domain="Visit", concept_ids=[10])
    cc = compile_protocol(_protocol(), CompileSpec(time_zero=tz, version="v2", outcome=outcome,
                                                   severity=resolve(con)))  # fmt: skip
    assert any("any SOFA organ score >= 3" in n and "death" in n for n in cc.frame_notes)
    con.execute(cc.frame_sql).df()
    with pytest.raises(CompileError, match="severity set"):
        compile_protocol(_protocol(), CompileSpec(time_zero=tz, outcome=outcome))


@pytest.mark.parametrize("name,v1,v2", [
    ("Number of deceased participants", False, True),
    ("dead at day 90", False, True),
    ("28-day mortality", True, True),
    ("Mortality of ICU patients", True, True),
    ("dead space ventilation", False, False),
    ("Number of deceased participants or with persistent organ dysfunction", False, False),
])  # fmt: skip
def test_death_words_are_v2_only(name, v1, v2):
    assert _death_only(name) is v1 and _death_only(name, v2=True) is v2


def test_stable_imputation_with_a_duplicated_confounder():
    rng = np.random.default_rng(3)
    n = 400
    x = rng.normal(2, 1, n)
    d = pd.DataFrame({"lactate": x, "serum_lactate": x, "age": rng.normal(60, 10, n),
                      "treated": rng.integers(0, 2, n), "event": rng.integers(0, 2, n),
                      "never": 0.0, "scale": x * 1e4})  # a constant and a rescaled copy
    miss = rng.random(n) < 0.3
    d.loc[miss, ["lactate", "serum_lactate"]] = np.nan
    d.loc[rng.random(n) < 0.2, "age"] = np.nan
    with warnings.catch_warnings():
        warnings.simplefilter("error", RuntimeWarning)
        sets = sens.mice(d, ["lactate", "serum_lactate", "age"],
                         ["lactate", "serum_lactate", "age", "treated", "event", "never",
                          "scale"], m=3,
                         iterations=5, seed=1, stable=True)  # fmt: skip
    for s in sets:
        assert not s[["lactate", "serum_lactate", "age"]].isna().any().any()
        assert np.isfinite(s[["lactate", "serum_lactate", "age"]].to_numpy()).all()
    # item 37's draws are the default and unchanged
    a = sens.mice(d, ["age"], ["age", "treated"], m=1, iterations=2, seed=1)
    b = sens.mice(d, ["age"], ["age", "treated"], m=1, iterations=2, seed=1, stable=False)
    pd.testing.assert_frame_equal(a[0], b[0])


def test_a_protocol_confounder_replaces_the_same_severity_column():
    from tests.test_severity import _db as frame_db

    con = frame_db()
    sev = resolve(con, sofa=False)
    lac = sev.items["lactate"]
    p = _protocol()
    p.assignment.confounders = [ConceptRef(name="serum lactate", domain="Measurement",
                                           omop_concept_id=lac.concept_ids[0])]
    tz = EventDef(domain="Visit", concept_ids=[10])
    cc = compile_protocol(p, CompileSpec(time_zero=tz, version="v2", severity=sev))
    assert "serum_lactate" in cc.frame_columns and "lactate" not in cc.frame_columns
    assert any("lactate left out: the protocol's confounder serum_lactate" in n
               for n in cc.frame_notes)
    assert "creatinine" in cc.frame_columns  # other severity columns stay


def test_merged_severity_items_keep_their_time_varying_values():
    """The Hellbender crash (2026-12-13): every time-varying column must be a frame column."""
    from tests.test_severity import _db as frame_db

    con = frame_db()
    sev = resolve(con, sofa=False)
    p = _protocol()
    p.assignment.confounders = [
        ConceptRef(name="serum lactate", domain="Measurement",
                   omop_concept_id=sev.items["lactate"].concept_ids[0]),
        ConceptRef(name="mechanical ventilation", domain=sev.items["ventilation"].domain,
                   omop_concept_id=sev.items["ventilation"].concept_ids[0])]  # fmt: skip
    tz = EventDef(domain="Visit", concept_ids=[10])
    cc = compile_protocol(p, CompileSpec(time_zero=tz, version="v2", severity=sev))
    assert cc.tv_sql is not None
    assert set(cc.tv_columns[2:]) <= set(cc.frame_columns)
    assert "serum_lactate" in cc.tv_columns and "lactate" not in cc.tv_columns
    assert "mechanical_ventilation" in cc.tv_columns and "ventilation" not in cc.tv_columns
    tv = con.execute(cc.tv_sql).df()
    row = tv[(tv.person_id == 2) & tv.serum_lactate.notna()]
    assert len(row) == 1 and abs(row.time.iloc[0] - 1.25) < 1e-6  # p2's lactate on day 1.25
