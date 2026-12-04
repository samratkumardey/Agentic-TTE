"""The secondary arm's rule book (agentic_tte/agents/rulebook.py, SCORING.md item 38): each
rule on hand-made protocols and data, and a rule-guided Replay on a small database, with and
without a flagged stage."""

from pathlib import Path

import pandas as pd

from agentic_tte.agents import rulebook as rb
from agentic_tte.agents.autonomy import ICU_VISIT, INPATIENT_VISIT
from agentic_tte.omop.concept_sets import ConceptSet, ConceptSetBook
from agentic_tte.protocol import (
    ConceptRef,
    Criterion,
    CriterionAtom,
    Duration,
    Outcome,
    TargetTrialProtocol,
    TemporalConstraint,
    TreatmentComponent,
    TreatmentStrategy,
    ValueConstraint,
)
from agentic_tte.synth import omop as so
from tests.test_compiler import D, H


def arm(label, drug, comparator=False, grace=True):
    return TreatmentStrategy(label=label, is_comparator=comparator,
                             grace_period=Duration(amount=24, unit="hour") if grace else None,
                             components=[TreatmentComponent(
                                 concept=ConceptRef(name=drug, domain="Drug"))])  # fmt: skip


def protocol(*criteria, arms=None, conditions=("Septic Shock",), drug="hydrocortisone"):
    p = TargetTrialProtocol(
        protocol_id="T", eligibility=list(criteria),
        treatment_strategies=arms or [arm("Hydrocortisone", drug),
                                      arm("Placebo", "placebo", comparator=True, grace=False)],
        outcomes=[Outcome(name="28-day mortality", primary=True,
                          horizon=Duration(amount=28, unit="day"))])  # fmt: skip
    return p.model_copy(update={"source": p.source.model_copy(
        update={"conditions": list(conditions)})})


SHOCK = Criterion(id="I1", kind="inclusion", text="septic shock in the ICU", atoms=[
    CriterionAtom(concepts=[ConceptRef(name="septic shock", domain="Condition")])])


def test_disease_defining_inclusions():
    p = protocol(SHOCK, Criterion(id="I2", kind="inclusion", text="norepinephrine", atoms=[
        CriterionAtom(concepts=[ConceptRef(name="norepinephrine", domain="Drug")])]))
    assert rb.disease_defining(p, "I1") and not rb.disease_defining(p, "I2")
    assert not rb.disease_defining(protocol(SHOCK, conditions=()), "I1")


def test_design_rules_d1_d3_d7_and_the_balance_advice():
    look_ahead = Criterion(id="I3", kind="inclusion", text="septic shock confirmed later",
                           atoms=[CriterionAtom(
                               concepts=[ConceptRef(name="septic shock", domain="Condition")],
                               temporal=TemporalConstraint(relation="x_after_y",
                                                           anchor="time zero"))])  # fmt: skip
    qualitative = Criterion(id="I4", kind="inclusion", text="vasopressor present", atoms=[
        CriterionAtom(concepts=[ConceptRef(name="norepinephrine", domain="Drug")],
                      value=ValueConstraint(comparator="present", text="present"))])
    r = rb.design(protocol(SHOCK, look_ahead, qualitative))
    assert [f.id for f in r.flags] == ["RB-D3:I3"]  # defines the population, cannot compile
    assert any("I4" in n or "value removed" in n for n in r.notes)  # RB-D3 dropped the value
    i4 = next(c for c in r.answer["changes"]["eligibility"] if c["id"] == "I4")
    assert i4["atoms"][0]["value"] is None
    # RB-D1: two treatment arms are not the Repair agent's to leave.
    two = protocol(SHOCK, arms=[arm("A", "hydrocortisone"), arm("B", "fludrocortisone")])
    assert [f.rule for f in rb.design(two).flags] == ["RB-D1"]
    # RB-D7: a failed audit check with nothing to edit is flagged.
    r = rb.design(protocol(SHOCK), failed_checks=["A-f"])
    assert [f.id for f in r.flags] == ["RB-D7:A-f"] and "changes" not in r.answer
    # RB-D6: the Clinician's balance advice is applied, labelled.
    r = rb.design(protocol(SHOCK), balance_confounders=[{"name": "age", "domain": "Demographic"}])
    assert r.answer["confounders"] == [{"name": "age", "domain": "Demographic"}] and not r.flags


def _units_db():
    t = pd.Timestamp("2020-01-01 08:00")
    concept = pd.DataFrame({"concept_id": [3, ICU_VISIT, INPATIENT_VISIT],
                            "concept_name": ["Lactate [Moles/volume] in Blood", "Intensive Care",
                                             "Inpatient Visit"],
                            "domain_id": ["Measurement", "Visit", "Visit"],
                            "standard_concept": ["S"] * 3})  # fmt: skip
    meas = pd.DataFrame({"person_id": [1, 2, 3], "measurement_concept_id": [3, 3, 3],
                         "measurement_datetime": [t] * 3, "measurement_date": [t.date()] * 3,
                         "value_as_number": [2.5, 1.0, 3.0], "unit_concept_id": [None] * 3,
                         "unit_source_value": ["mmol/L"] * 3})  # fmt: skip
    visit = pd.DataFrame({"person_id": [1, 2, 3], "visit_concept_id": INPATIENT_VISIT,
                          "visit_start_datetime": t, "visit_start_date": t.date()})
    icu = pd.DataFrame({"person_id": [1, 2, 3], "visit_detail_concept_id": ICU_VISIT,
                        "visit_detail_start_datetime": t, "visit_detail_start_date": t.date()})
    return so.write_duckdb({"concept": concept, "measurement": meas, "visit_occurrence": visit,
                            "visit_detail": icu})


def _set(key, scope, name, domain, status="proposed", ids=(), note=None):
    return ConceptSet(key=key, scope=scope, criterion_text=name, concept_name=name, domain=domain,
                      concept_ids=list(ids), status=status, note=note)


def test_concept_rules_c2_c3_c4_and_placebo_skipped():
    con = _units_db()
    lactate = Criterion(id="I2", kind="inclusion", text="lactate > 18 mg/dL", atoms=[
        CriterionAtom(concepts=[ConceptRef(name="lactate", domain="Measurement")],
                      value=ValueConstraint(comparator=">", value=18, unit="mg/dL"))])
    p = protocol(SHOCK, lactate, drug="colloids")
    book = ConceptSetBook(protocol_id="T", protocol_version=1, sets=[
        _set("T:Hydrocortisone:colloids", "treatment", "colloids", "Drug", "no_match",
             note="data rule: no vocabulary candidate, and no concept in use in the data"),
        _set("T:Placebo:placebo", "treatment", "placebo", "Drug", "no_match"),
        _set("I1:septic shock", "eligibility", "septic shock", "Condition", "no_match"),
        _set("I2:lactate", "eligibility", "lactate", "Measurement", ids=[3]),
    ])  # fmt: skip
    template = {"reviewer": "", "decisions": {
        "T:Hydrocortisone:colloids": {"action": "unmappable", "concept_ids": []},
        "T:Placebo:placebo": {"action": "unmappable", "concept_ids": []},
        "I1:septic shock": {"action": "unmappable", "concept_ids": []},
        "I2:lactate": {"action": "approve", "concept_ids": [3]}}}  # fmt: skip
    r = rb.concepts(con, p, book, template)
    assert sorted(f.id for f in r.flags) == ["RB-C2:T:Hydrocortisone:colloids",
                                             "RB-C3:I1:septic shock", "RB-C4:I2:lactate"]
    assert r.answer["decisions"]["decisions"]["I2:lactate"]["action"] == "approve"
    assert r.answer["spec"] is None  # tz-v1 after the answer
    # The same threshold in the data's unit is not flagged.
    lactate.atoms[0].value.unit = "mmol/L"
    r = rb.concepts(con, protocol(SHOCK, lactate), book, template)
    assert "RB-C4:I2:lactate" not in {f.id for f in r.flags}


def test_signoff_reads_only_the_report_structure():
    ok = "## Reviews\n## Run log\n## Effect estimates\nHR 9.9\n## Limitations\n"
    assert rb.signoff(ok).answer["approve"] is True
    bad = rb.signoff("## Reviews\n")
    assert bad.answer["approve"] is False and "pipeline error" in bad.answer["note"]
    assert rb.check_reasons([{"id": "RB-C2:x"}], {"RB-C2:x": " "}) == ["RB-C2:x"]
    assert rb.check_reasons([{"id": "RB-C2:x"}], {"RB-C2:x": "same ingredient"}) == []


def _small_db(path=None):
    from agentic_tte.omop.vocab import load_athena

    t = pd.Timestamp("2020-01-01 08:00")
    ids = list(range(1, 31))
    tables = {
        "person": pd.DataFrame({"person_id": ids, "gender_concept_id": 8507, "year_of_birth": 1960,
                                "month_of_birth": 1, "day_of_birth": 1,
                                "birth_datetime": pd.Timestamp("1960-01-01")}),
        "observation_period": pd.DataFrame({"person_id": ids,
                                            "observation_period_start_date": (t - D * 30).date(),
                                            "observation_period_end_date": (t + D * 90).date()}),
        "visit_occurrence": pd.DataFrame({"person_id": ids, "visit_concept_id": INPATIENT_VISIT,
                                          "visit_start_datetime": t - H,
                                          "visit_start_date": t.date(),
                                          "visit_end_datetime": t + D * 10,
                                          "visit_end_date": (t + D * 10).date()}),
        "visit_detail": pd.DataFrame({"person_id": ids, "visit_detail_concept_id": ICU_VISIT,
                                      "visit_detail_start_datetime": t,
                                      "visit_detail_start_date": t.date()}),
        "condition_occurrence": pd.DataFrame({"person_id": ids, "condition_concept_id": 196236,
                                              "condition_start_datetime": t,
                                              "condition_start_date": t.date()}),
        "drug_exposure": pd.DataFrame(
            [{"person_id": i, "drug_concept_id": 9000021,
              "drug_exposure_start_datetime": t + 5 * H, "drug_exposure_start_date": t.date()}
             for i in ids[:12]]),
        "measurement": pd.DataFrame({"person_id": [1], "measurement_concept_id": [9000030],
                                     "measurement_datetime": [t], "measurement_date": [t.date()],
                                     "value_as_number": [3.0], "unit_concept_id": [None]}),
        "death": pd.DataFrame({"person_id": [1, 15], "death_date": [(t + D * 5).date()] * 2,
                               "death_datetime": [t + D * 5] * 2}),
    }  # fmt: skip
    con = so.write_duckdb(tables, path) if path else so.write_duckdb(tables)
    load_athena(con, Path(__file__).parent / "fixtures" / "vocab")
    con.execute(f"INSERT INTO concept (concept_id, concept_name, domain_id, vocabulary_id, "
                f"concept_class_id, standard_concept, concept_code) VALUES "
                f"({ICU_VISIT}, 'Intensive Care', 'Visit', 'Visit', 'Visit', 'S', 'ICU'), "
                f"({INPATIENT_VISIT}, 'Inpatient Visit', 'Visit', 'Visit', 'Visit', 'S', 'IP')")
    return con


def _run(p, contrast="hydrocortisone vs placebo"):
    from langgraph.checkpoint.memory import InMemorySaver

    from agentic_tte.graph import build_replay, pending
    from agentic_tte.omop import DataContext

    graph = build_replay(_small_db(), checkpointer=InMemorySaver(), autonomy=True, rulebook=True,
                         repair=True, contrast=contrast,  # as the secondary arm runs
                         context=DataContext(data_classification="synthetic"))
    cfg = {"configurable": {"thread_id": "t"}}
    graph.invoke({"protocol": p.model_dump(mode="json")}, cfg)
    return graph, cfg, pending(graph, cfg)


def test_a_rule_guided_run_without_flags_is_signed_off_by_the_rules():
    graph, cfg, ask = _run(protocol(SHOCK))
    assert ask is None
    state = graph.get_state(cfg).values
    assert state["status"] == "signed_off"
    assert {r["stage"]: r["auto"] for r in state["reviews"]} == {
        "design": "rule", "concepts": "rule", "gate": "rule", "signoff": "rule"}
    assert "RULE-GUIDED REVIEW" in state["report"] and "AUTO-APPROVED" not in state["report"]
    assert "## Rule book (rulebook-v1): design review" in state["report"]


def test_a_flagged_stage_pauses_and_needs_a_reason_per_flag():
    from langgraph.types import Command

    from agentic_tte.graph import pending

    graph, cfg, ask = _run(protocol(SHOCK, arms=[arm("A", "hydrocortisone"),
                                                 arm("B", "norepinephrine")]),
                          contrast=None)  # fmt: skip
    assert ask["stage"] == "design" and [f["id"] for f in ask["rulebook"]["flags"]] == [
        "RB-D1:arms"]
    # A missing reason is refused by `replay resume` before the graph resumes (CLI test).
    arms = [a.model_dump(mode="json") for a in protocol(SHOCK, arms=[
        arm("A", "hydrocortisone"), arm("B", "norepinephrine", comparator=True)]
    ).treatment_strategies]  # fmt: skip
    why = {"RB-D1:arms": "the registry's contrast is A vs B"}
    graph.invoke(Command(resume={"reviewer": "SKD", "changes": {"treatment_strategies": arms},
                                 "rulebook_reasons": why}), cfg)  # fmt: skip
    # The small vocabulary has no candidate for the comparator drug: RB-C2 flags it.
    ask = pending(graph, cfg)
    assert ask["stage"] == "concepts"
    assert [f["id"] for f in ask["rulebook"]["flags"]] == ["RB-C2:T:B:norepinephrine"]
    dec = ask["rulebook"]["answer"]["decisions"]
    dec = {**dec, "reviewer": "SKD", "decisions": {**dec["decisions"], "T:B:norepinephrine": {
        "action": "replace", "concept_ids": [9000060], "note": "the same ingredient"}}}
    graph.invoke(Command(resume={"decisions": dec, "spec": None, "rulebook_reasons": {
        "RB-C2:T:B:norepinephrine": "9000060 Norepinephrine is the ingredient"}}), cfg)
    assert pending(graph, cfg) is None
    state = graph.get_state(cfg).values
    design = [r for r in state["reviews"] if r["stage"] == "design"][0]
    assert design["auto"] is False and "RB-D1:arms" in design["decision"]
    assert "the registry's contrast" in design["note"]
    concepts = [r for r in state["reviews"] if r["stage"] == "concepts"][0]
    assert concepts["auto"] is False and "is the ingredient" in concepts["note"]
    # No one in the small database takes the comparator: the gate is red (nothing judged).
    assert state["status"] == "blocked" and state["log"][-1] == "gate: red"


def test_cli_pauses_on_flags_and_refuses_a_resume_without_reasons(tmp_path):
    """`replay start --rulebook` writes the rule answer and the flags; `replay resume` needs a
    reason for every flag, then keeps the answered flags beside the run."""
    import json

    from typer.testing import CliRunner

    from agentic_tte.cli import app

    db = tmp_path / "small.duckdb"
    _small_db(db).close()
    proto = tmp_path / "p.json"
    proto.write_text(protocol(SHOCK, arms=[arm("A", "hydrocortisone"),
                                           arm("B", "norepinephrine")]).model_dump_json(),
                     encoding="utf-8")  # fmt: skip
    out, run = tmp_path / "run", CliRunner().invoke
    r = run(app, ["replay", "start", "-o", str(out), "--db", str(db), "--protocol", str(proto),
                  "--classification", "synthetic", "--bootstrap", "0", "--repair",
                  "--contrast", "", "--rulebook"])  # fmt: skip
    assert r.exit_code == 2 and "needs --autonomy" in r.output
    r = run(app, ["replay", "start", "-o", str(out), "--db", str(db), "--protocol", str(proto),
                  "--classification", "synthetic", "--bootstrap", "0", "--repair",
                  "--contrast", "", "--autonomy", "--rulebook"])  # fmt: skip
    assert r.exit_code == 0, r.output
    assert "RULE BOOK rulebook-v1" in r.output and "waiting for the design review" in r.output
    assert json.loads((out / "rulebook.json").read_text("utf-8")) == {"RB-D1:arms": ""}
    assert "RB-D1" in (out / "rulebook.md").read_text("utf-8")
    p = json.loads((out / "protocol.json").read_text("utf-8"))
    for a in p["treatment_strategies"]:
        a["is_comparator"] = a["label"] == "B"
    (out / "design.json").write_text(json.dumps({
        "reviewer": "SKD", "confounders": None,
        "changes": {"treatment_strategies": p["treatment_strategies"]}}), "utf-8")
    r = run(app, ["replay", "resume", "-o", str(out)])
    assert r.exit_code == 2 and "give a reason" in r.output
    (out / "rulebook.json").write_text(json.dumps({"RB-D1:arms": "A vs B, as registered"}),
                                       "utf-8")  # fmt: skip
    r = run(app, ["replay", "resume", "-o", str(out)])
    assert r.exit_code == 0, r.output
    assert "waiting for the concepts review" in r.output
    assert list(out.glob("rulebook_design_*_reasons.json"))
    dec = json.loads((out / "decisions.json").read_text("utf-8"))
    assert dec["reviewer"] == ""
    assert dec["decisions"]["T:B:norepinephrine"]["action"] == "unmappable"
    assert json.loads((out / "spec.json").read_text("utf-8"))["time_zero"]["concept_ids"]
    # `replay stop`: a rule says the trial fails, so the user ends the run with a reason
    flags = json.loads((out / "rulebook_flags.json").read_text("utf-8"))
    assert flags, "the concepts stage is flagged (RB-C2: no norepinephrine in the data)"
    r = run(app, ["replay", "stop", "-o", str(out), "--reviewer", "SKD",
                  "--reason", "no concept for the comparator: the trial fails (RB-C2)"])
    assert r.exit_code == 2 and "give a reason" in r.output
    (out / "rulebook.json").write_text(json.dumps({f["id"]: "absent" for f in flags}), "utf-8")
    r = run(app, ["replay", "stop", "-o", str(out), "--reviewer", "SKD",
                  "--reason", "no concept for the comparator: the trial fails (RB-C2)"])
    assert r.exit_code == 0, r.output
    res = json.loads((out / "result.json").read_text("utf-8"))
    assert res["status"] == "stopped" and res["analysis"] is None
    assert "concepts review by SKD" in res["stop_reason"]
    assert not (out / "pending.txt").exists() and list(out.glob("rulebook_concepts_*_reasons.json"))
    assert "Replay stopped" in (out / "report.md").read_text("utf-8")
    from agentic_tte.agents.concordance import Emulation

    assert Emulation.model_validate({**res, "nct_id": "NCT0"}).status == "stopped"
    r = run(app, ["replay", "stop", "-o", str(out), "--reviewer", "SKD", "--reason", "again"])
    assert r.exit_code == 2 and "not waiting" in r.output
