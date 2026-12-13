"""Pipeline v2 wired into the Replay (SCORING item 39): one switch (``pipeline="v2"``) runs
data-v3, compiler-v2 with the severity set, statistician-v2 and rulebook-v2, on the rule book's
small database; v1 stays the default."""

from pathlib import Path

import pytest

from agentic_tte.agents import rulebook as rb
from agentic_tte.omop.concept_sets import ConceptSetBook
from tests.test_e2b_sofa import CODES
from tests.test_rulebook import SHOCK, _set, _small_db, protocol

ROOT = Path(__file__).parents[1]


def _v2_db():
    con = _small_db()
    # CDM 5.4 columns the severity set reads, absent from the rule book's small tables
    for table, col, typ in [("visit_occurrence", "visit_source_value", "VARCHAR"),
                            ("drug_exposure", "drug_exposure_end_datetime", "TIMESTAMP"),
                            ("measurement", "unit_source_value", "VARCHAR"),
                            ("measurement", "value_source_value", "VARCHAR")]:  # fmt: skip
        con.execute(f"ALTER TABLE {table} ADD COLUMN IF NOT EXISTS {col} {typ}")
    con.execute("CREATE TABLE IF NOT EXISTS procedure_occurrence (person_id BIGINT, "
                "procedure_concept_id BIGINT, procedure_datetime TIMESTAMP, procedure_date DATE)")
    rows = [(i, n, v, c) for i, (n, v, c) in CODES.items() if i < 1000]
    rows.append((37158404, "Invasive mechanical ventilation", "SNOMED", "v"))
    con.execute("INSERT INTO concept (concept_id, concept_name, domain_id, vocabulary_id, "
                "concept_class_id, standard_concept, concept_code) VALUES " + ", ".join(
                    f"({i}, '{n}', 'Measurement', '{v}', 'X', 'S', '{c}')"
                    for i, n, v, c in rows))  # fmt: skip
    return con


def _run(pipeline, **kw):
    from langgraph.checkpoint.memory import InMemorySaver

    from agentic_tte.graph import build_replay, pending
    from agentic_tte.omop import DataContext

    graph = build_replay(_v2_db(), checkpointer=InMemorySaver(), autonomy=True, repair=True,
                         contrast="hydrocortisone vs placebo", pipeline=pipeline,
                         context=DataContext(data_classification="synthetic"), **kw)
    cfg = {"configurable": {"thread_id": "t"}}
    graph.invoke({"protocol": protocol(SHOCK).model_dump(mode="json")}, cfg)
    assert pending(graph, cfg) is None
    return graph.get_state(cfg).values


def test_rule_guided_v2_run():
    state = _run("v2", rulebook=True)
    assert state["status"] == "signed_off"
    rep = state["report"]
    assert "PIPELINE v2" in rep and "## Rule book (rulebook-v2): design review" in rep
    assert "RB-D5-v2" in rep and "rulebook-v1" not in rep
    assert any(m.startswith("compiler-v2 with severity set severity-v1") for m in state["log"])
    assert any("data rules (data-v3)" in m for m in state["log"])
    cols = state["compiled"]["frame_columns"]
    assert {"age", "female", "vasopressor", "ventilation", "sofa"} <= set(cols)
    assert state["compiled"]["spec"]["version"] == "v2"
    # statistician-v2's S-MI path ran (too few events here for an estimate)
    a = state["analysis"]
    assert a["version"] == "v2"
    assert "confounder 'lactate' is missing for every patient: left out" in a["notes"]
    assert {r["reviewer"] for r in state["reviews"]} == {rb._reviewer("rulebook-v2")}


def test_autonomous_v2_run_and_v1_default():
    from agentic_tte.graph import AutoApprove

    policy = AutoApprove.model_validate_json(
        (ROOT / "eval/policies/autonomous-v1.json").read_text(encoding="utf-8"))
    state = _run("v2", auto=policy)
    assert "PIPELINE v2" in state["report"] and state["compiled"]["spec"]["version"] == "v2"
    v1 = _run("v1", auto=policy)
    assert "PIPELINE v2" not in v1["report"] and v1["compiled"]["spec"]["version"] == "v1"
    assert "sofa" not in v1["compiled"]["frame_columns"]
    assert not any("data-v3" in m for m in v1["log"])
    with pytest.raises(ValueError, match="unknown pipeline"):
        _run("v3")


def test_rulebook_v2_composites_and_ratios_follow_a1_a3():
    p = protocol(SHOCK)
    book = ConceptSetBook(protocol_id="T", protocol_version=1, sets=[
        _set("O:death or dialysis", "outcome", "death or dialysis", "Condition", "no_match"),
        _set("O:death or dialysis#2:Procedure:dialysis", "outcome", "dialysis", "Procedure",
             ids=[9000021], note="in use and matching the name"),
        _set("I1:septic shock", "eligibility", "septic shock", "Condition", "no_match"),
        _set("I1:septic shock#numerator", "eligibility", "a", "Measurement", ids=[1]),
        _set("I1:septic shock#denominator", "eligibility", "b", "Measurement", ids=[2]),
    ])  # fmt: skip
    template = {"decisions": {}}
    v1 = rb.concepts(_small_db(), p, book, template)
    assert {f.rule for f in v1.flags} == {"RB-C2", "RB-C3"}
    v2 = rb.concepts(_small_db(), p, book, template, rules="rulebook-v2")
    assert v2.flags == [] and v2.rules == "rulebook-v2"
    assert any(n.startswith("RB-D5-v2") for n in v2.notes)
    assert "data-v3" in v2.notes[0]
    with pytest.raises(ValueError, match="unknown rule book"):
        rb.gate("rulebook-v9")
