"""End-to-end Replay on synthetic OMOP through the LangGraph workflow: Trialist (scripted LLM on
the real NCT03872011 registry record) -> design review -> concept review -> compile -> gate
-> gate review -> statistics -> report, checked against potential-outcome truth."""

import json
from pathlib import Path

import numpy as np
import pytest
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.types import Command

from agentic_tte.faults import new_user_exclusion
from agentic_tte.graph import AUTO_REVIEWER, AutoApprove, build_replay, pending
from agentic_tte.llm import ScriptedClient
from agentic_tte.omop import DataContext
from agentic_tte.protocol import TargetTrialProtocol
from agentic_tte.synth import omop as so
from agentic_tte.synth.dgp import Scenario, generate
from tests.test_trialist import _respond

CONFOUNDERS = [{"name": "age", "domain": "Demographic"}, {"name": "sex", "domain": "Demographic"},
               {"name": "sofa", "domain": "Measurement"},
               {"name": "lactate", "domain": "Measurement"}]  # fmt: skip
SPEC = {"time_zero": {"domain": "Visit", "concept_ids": [so.ICU_VISIT],
                      "note": "ICU admission with septic shock (synthetic index visit)"}}


def clinician_decisions(template: dict) -> dict:
    """What a reviewer would answer for the synthetic database: the study drug stands in for
    the trial's hydrocortisone (a surrogate, with a note), local concepts for SOFA and lactate,
    and the made-up criteria are unmappable."""
    out = {"reviewer": "Dr Test", "decisions": {}}
    for key, d in template["decisions"].items():
        if key.startswith(("T:", "E-new-user:")):
            out["decisions"][key] = {"action": "surrogate", "concept_ids": [so.STUDY_DRUG],
                                     "note": "synthetic study drug stands in for the trial arm"}
        elif key == "C:sofa":
            out["decisions"][key] = {"action": "replace", "concept_ids": [so.SOFA]}
        elif key == "C:lactate":
            out["decisions"][key] = {"action": "replace", "concept_ids": [so.LACTATE]}
        else:
            out["decisions"][key] = {"action": d["action"], "concept_ids": d["concept_ids"]}
    return out


@pytest.fixture(scope="module")
def synthetic():
    cohort = generate(Scenario(n=3000, horizon_days=90.0), with_truth=False)
    return cohort, so.write_duckdb(so.to_omop(cohort))


OVERRIDE = {"reviewer": "Dr Test", "override_audit": {
    "reason": "synthetic test data: no one has the treatment before time zero"}}


def _run(con, study, context, **kw):
    graph = build_replay(con, llm=ScriptedClient(_respond, max_retries=1), context=context,
                         checkpointer=InMemorySaver(), **kw)  # fmt: skip
    cfg = {"configurable": {"thread_id": "t1"}}
    graph.invoke({"study": study}, cfg)
    return graph, cfg


def test_replay_end_to_end(synthetic, nct03872011_study):
    cohort, con = synthetic
    graph, cfg = _run(con, nct03872011_study, DataContext(data_classification="synthetic"),
                      design_hr=0.6)

    ask = pending(graph, cfg)
    assert ask["stage"] == "design" and ask["protocol"]["source"]["nct_id"] == "NCT03872011"
    graph.invoke(Command(resume={"confounders": CONFOUNDERS, "reviewer": "Dr Test"}), cfg)

    ask = pending(graph, cfg)
    assert ask["stage"] == "concepts" and "septic shock" in ask["review_sheet"]
    assert any(k.startswith("C:sofa") for k in ask["decisions_template"]["decisions"])
    graph.invoke(Command(resume={"decisions": clinician_decisions(ask["decisions_template"]),
                                 "spec": SPEC}), cfg)  # fmt: skip

    ask = pending(graph, cfg)  # the Protocol Auditor sends the design back
    assert ask["stage"] == "design" and "Failed:** A-f" in ask["audit"]
    p = TargetTrialProtocol.model_validate(ask["protocol"])
    fix = [c.model_dump(mode="json") for c in [*p.eligibility, new_user_exclusion(p)]]
    graph.invoke(Command(resume={"changes": {"eligibility": fix}, "reviewer": "Dr Test"}), cfg)

    ask = pending(graph, cfg)  # a new concept: the new-user exclusion's treatment set
    assert ask["stage"] == "concepts"
    assert any(k.startswith("E-new-user:") for k in ask["decisions_template"]["decisions"])
    graph.invoke(Command(resume={"decisions": clinician_decisions(ask["decisions_template"]),
                                 "spec": SPEC}), cfg)  # fmt: skip

    ask = pending(graph, cfg)  # amber: made-up criteria unmappable, local vocabulary only
    assert ask["stage"] == "gate" and "AMBER" in ask["gate"]
    graph.invoke(Command(resume={"proceed": True, "reviewer": "Dr Test",
                                 "note": "synthetic run"}), cfg)  # fmt: skip

    ask = pending(graph, cfg)  # the report waits for sign-off
    assert ask["stage"] == "signoff" and "Status: **done**" in ask["report"]
    state = graph.invoke(Command(resume={"approve": True, "reviewer": "Dr Test",
                                         "note": "methods checked"}), cfg)  # fmt: skip
    assert state["status"] == "signed_off" and pending(graph, cfg) is None
    assert [r["stage"] for r in state["reviews"]] == ["design", "concepts", "design", "concepts",
                                                      "gate", "signoff"]  # fmt: skip
    assert not any(r["auto"] for r in state["reviews"])
    assert "audit: failed A-f" in state["report"] and "audit: passed" in state["report"]
    assert "Status: **signed_off**" in state["report"] and "AUTO-APPROVED" not in state["report"]
    assert "| signoff | Dr Test | no | approve | methods checked |" in state["report"]
    versions = [v["version"] for v in state["versions"]]
    # draft, design (confounders), concepts, design (new-user exclusion), concepts
    assert versions == [1, 2, 3, 4, 5]
    a = state["analysis"]
    assert a["primary_method"] == "clone-censor-weight"  # the arm has a 12-hour grace period
    assert a["confounders"] == ["age", "female", "sofa", "lactate"]
    est = {e["method"]: e for e in a["estimates"]}
    truth = cohort.truth_in(cohort.frame.person_id, "t1")  # everyone is eligible here
    for m in ("clone-censor-weight", "iptw"):
        assert abs(np.log(est[m]["hr"]) - np.log(truth)) < 0.15, (m, est[m]["hr"], truth)
        assert est[m]["lower"] <= truth <= est[m]["upper"]
    # Confounding by indication: the crude estimate is further from the truth.
    assert abs(np.log(est["crude"]["hr"]) - np.log(truth)) > abs(np.log(est["iptw"]["hr"])
                                                                - np.log(truth))  # fmt: skip
    assert max(a["smd_after"].values()) < 0.1
    rep = state["report"]
    for text in ("# Replay: NCT03872011", "Data Support Gate", "Attrition", "Effect estimates",
                 "clone-censor-weight (primary)", "gate limitations accepted by Dr Test"):
        assert text in rep, text
    # Only aggregates in the state: no frame, and the run is serializable as it is.
    assert not {"frame", "rows"} & set(state)
    assert len(json.dumps(state, default=str)) < 400_000


def test_red_gate_stops_the_run(synthetic, nct03872011_study):
    _, con = synthetic
    graph, cfg = _run(con, nct03872011_study, DataContext())  # classification not declared
    graph.invoke(Command(resume={"reviewer": "Dr Test"}), cfg)  # approve the design as drafted
    ask = pending(graph, cfg)
    graph.invoke(Command(resume={"decisions": clinician_decisions(ask["decisions_template"]),
                                 "spec": SPEC}), cfg)  # fmt: skip
    assert pending(graph, cfg)["stage"] == "design"  # the audit fails first (A-f)
    graph.invoke(Command(resume=OVERRIDE), cfg)
    state = graph.get_state(cfg).values
    assert pending(graph, cfg) is None  # no gate review: red blocks
    assert state["status"] == "blocked" and "analysis" not in state
    assert "run blocked" in state["report"]


def test_reviewer_can_stop_at_an_amber_gate(synthetic, nct03872011_study):
    _, con = synthetic
    graph, cfg = _run(con, nct03872011_study, DataContext(data_classification="synthetic"))
    graph.invoke(Command(resume={"confounders": CONFOUNDERS}), cfg)
    ask = pending(graph, cfg)
    graph.invoke(Command(resume={"decisions": clinician_decisions(ask["decisions_template"]),
                                 "spec": SPEC}), cfg)  # fmt: skip
    graph.invoke(Command(resume=OVERRIDE), cfg)  # audit override, with a reason
    assert pending(graph, cfg)["stage"] == "gate"
    state = graph.invoke(Command(resume={"proceed": False, "reviewer": "Dr Test",
                                         "note": "too few patients"}), cfg)
    assert state["status"] == "stopped" and "analysis" not in state
    assert state["stop_reason"] == "stopped at the gate by Dr Test: too few patients"  # item 41
    assert pending(graph, cfg) is None  # nothing to sign off: no analysis was run


def _auto(**kw):
    return AutoApprove(design={"confounders": CONFOUNDERS}, spec=SPEC, overrides={
        k: v for k, v in clinician_decisions({"decisions": {
            "T:Vitamin C,thiamine,hydrocortisone:hydrocortisone": {}, "C:sofa": {},
            "C:lactate": {}}})["decisions"].items()}, **kw)  # fmt: skip


def test_auto_approve_runs_without_a_person_and_says_so(synthetic, nct03872011_study):
    """Batch benchmarking: no interrupts at all (no checkpointer needed), every review
    recorded as automatic, and the report can never read as signed off."""
    _, con = synthetic
    graph = build_replay(con, llm=ScriptedClient(_respond, max_retries=1),
                         context=DataContext(data_classification="synthetic"), auto=_auto())
    state = graph.invoke({"study": nct03872011_study})
    assert state["status"] == "auto_approved"
    assert all(r["auto"] and r["reviewer"] == AUTO_REVIEWER for r in state["reviews"])
    assert [r["stage"] for r in state["reviews"]] == ["design", "concepts", "audit", "gate",
                                                      "signoff"]  # fmt: skip
    rep = state["report"]
    assert rep.splitlines()[2].startswith("> **AUTO-APPROVED BENCHMARK RUN.**")
    assert "design, concepts, audit, gate, signoff" in rep and "signed_off" not in rep
    assert "**Audit overridden** (A-f)" in rep and "(automatic)" in rep
    assert state["analysis"]["primary_method"] == "clone-censor-weight"


def test_auto_approve_can_cover_some_stages(synthetic, nct03872011_study):
    """Auto design and gate, but a person reviews the concepts and signs off: the report
    names exactly the automatic stages."""
    _, con = synthetic
    graph = build_replay(con, llm=ScriptedClient(_respond, max_retries=1),
                         context=DataContext(data_classification="synthetic"),
                         checkpointer=InMemorySaver(),
                         auto=_auto(stages={"design", "gate"}))  # fmt: skip
    cfg = {"configurable": {"thread_id": "partial"}}
    graph.invoke({"study": nct03872011_study}, cfg)
    ask = pending(graph, cfg)
    assert ask["stage"] == "concepts"
    graph.invoke(Command(resume={"decisions": clinician_decisions(ask["decisions_template"]),
                                 "spec": SPEC}), cfg)  # fmt: skip
    assert pending(graph, cfg)["stage"] == "signoff"  # the amber gate was auto-accepted
    state = graph.invoke(Command(resume={"approve": False, "reviewer": "Dr Test",
                                         "note": "recheck the surrogate"}), cfg)  # fmt: skip
    assert state["status"] == "returned"
    assert "No person reviewed: design, audit, gate." in state["report"]
    with pytest.raises(ValueError, match="compile spec"):
        AutoApprove().answer("concepts", {"decisions_template": {"decisions": {}}})


def test_cli_replay_resumes_from_checkpoints(tmp_path, nct03872011_study):
    """Each command builds a new graph: the run carries over in checkpoints.sqlite, as it
    would between a clinician's sessions."""
    from typer.testing import CliRunner

    from agentic_tte.agents import Trialist
    from agentic_tte.cli import app

    db = tmp_path / "synth.duckdb"
    so.write_duckdb(so.to_omop(generate(Scenario(n=800, horizon_days=90.0),
                                        with_truth=False)), db).close()  # fmt: skip
    draft = Trialist(ScriptedClient(_respond, max_retries=1)).draft_from_study(nct03872011_study)
    proto = tmp_path / "draft.json"
    proto.write_text(draft.model_dump_json(), encoding="utf-8")
    out, run = tmp_path / "run", CliRunner().invoke

    r = run(app, ["replay", "start", "-o", str(out), "--db", str(db), "--protocol", str(proto),
                  "--classification", "synthetic", "--bootstrap", "0"])  # fmt: skip
    assert r.exit_code == 0, r.output
    assert "waiting for the design review" in r.output
    r = run(app, ["replay", "resume", "-o", str(out)])  # design.json has no reviewer yet
    assert r.exit_code == 2 and "needs a reviewer" in r.output
    (out / "design.json").write_text(json.dumps({"reviewer": "Dr Test",
                                                 "confounders": CONFOUNDERS}), "utf-8")
    r = run(app, ["replay", "resume", "-o", str(out)])
    assert r.exit_code == 0, r.output
    assert "waiting for the concepts review" in r.output and (out / "review.md").exists()

    tmpl = json.loads((out / "decisions.json").read_text(encoding="utf-8"))
    (out / "decisions.json").write_text(json.dumps(clinician_decisions(tmpl)), "utf-8")
    spec = json.loads((out / "spec.json").read_text(encoding="utf-8"))
    assert spec["time_zero"]["concept_ids"] == []  # the reviewer fills this in
    (out / "spec.json").write_text(json.dumps({**spec, **SPEC}), "utf-8")
    r = run(app, ["replay", "resume", "-o", str(out)])
    assert r.exit_code == 0, r.output
    assert "waiting for the design review" in r.output
    assert "A-f" in (out / "audit.md").read_text(encoding="utf-8")
    assert json.loads((out / "design.json").read_text("utf-8"))["override_audit"] is None
    (out / "design.json").write_text(json.dumps(OVERRIDE), "utf-8")
    r = run(app, ["replay", "resume", "-o", str(out)])
    assert r.exit_code == 0, r.output
    assert "waiting for the gate review" in r.output and "AMBER" in (out / "gate.md").read_text(
        encoding="utf-8")  # fmt: skip

    (out / "gate.json").write_text(json.dumps({"proceed": True, "reviewer": "Dr Test"}), "utf-8")
    r = run(app, ["replay", "resume", "-o", str(out)])
    assert r.exit_code == 0, r.output
    assert "waiting for the signoff review" in r.output
    assert "clone-censor-weight (primary)" in (out / "report_draft.md").read_text("utf-8")

    (out / "signoff.json").write_text(json.dumps({"approve": True, "reviewer": "Dr Test"}),
                                      "utf-8")  # fmt: skip
    r = run(app, ["replay", "resume", "-o", str(out)])
    assert r.exit_code == 0, r.output
    assert "run signed_off" in r.output
    report = (out / "report.md").read_text(encoding="utf-8")
    assert "Status: **signed_off**" in report and "clone-censor-weight (primary)" in report
    # SCORING.md item 37 on the finished run: aggregates beside it, no estimate printed
    r = run(app, ["replay", "sensitivity", "-o", str(out), "--quick"])
    assert r.exit_code == 0, r.output
    assert "no estimate printed" in r.output
    sens = json.loads((out / "sensitivity" / "sensitivity.json").read_text("utf-8"))
    assert sens["positivity"]["support"] and len(sens["weighting"]) == 3
    assert "QUICK" in (out / "sensitivity" / "manifest.txt").read_text("utf-8")
    md = (out / "sensitivity" / "sensitivity.md").read_text("utf-8")
    for w in sens["weighting"]:
        if w["analysis"]:
            assert f"{w['analysis']['estimates'][0]['hr']:.3f}" not in md + r.output
    r = run(app, ["replay", "sensitivity", "-o", str(out)])
    assert r.exit_code == 2 and "runs once per run" in r.output
    r = run(app, ["replay", "start", "-o", str(out), "--db", str(db), "--protocol", str(proto),
                  "--classification", "synthetic"])  # fmt: skip
    assert r.exit_code == 2  # a run directory is never reused


def test_cli_auto_approve_policy(tmp_path):
    """`replay start --auto` runs a benchmark to the end in one command."""
    from typer.testing import CliRunner

    from agentic_tte.cli import app

    db = tmp_path / "synth.duckdb"
    so.write_duckdb(so.to_omop(generate(Scenario(n=600, horizon_days=90.0),
                                        with_truth=False)), db).close()  # fmt: skip
    proto = Path(__file__).parent / "fixtures" / "protocols" \
        / "NCT04134403.final-H100.qwen3-32b.json"  # fmt: skip
    policy = tmp_path / "policy.json"
    policy.write_text(AutoApprove(spec=SPEC, design={"confounders": CONFOUNDERS})
                      .model_dump_json(), encoding="utf-8")  # fmt: skip
    out = tmp_path / "run"
    r = CliRunner().invoke(app, ["replay", "start", "-o", str(out), "--db", str(db),
                                 "--protocol", str(proto), "--classification", "synthetic",
                                 "--auto", str(policy), "--bootstrap", "20"])  # fmt: skip
    assert r.exit_code == 0, r.output
    assert "AUTO-APPROVE" in r.output and "run auto_approved" in r.output
    report = (out / "report.md").read_text(encoding="utf-8")
    assert "AUTO-APPROVED BENCHMARK RUN" in report and not (out / "pending.txt").exists()
    assert json.loads((out / "run.json").read_text("utf-8"))["bootstrap"] == 20  # R4 setting
    r = CliRunner().invoke(app, ["replay", "sensitivity", "-o", str(out), "--quick"])
    assert r.exit_code == 0 and "no analysed result" in r.output  # item 37: nothing to do


def _to_audit(con, study):
    """Run to the first failed audit (the drafted design has no new-user exclusion)."""
    graph, cfg = _run(con, study, DataContext(data_classification="synthetic"))
    graph.invoke(Command(resume={"confounders": CONFOUNDERS, "reviewer": "Dr Test"}), cfg)
    ask = pending(graph, cfg)
    graph.invoke(Command(resume={"decisions": clinician_decisions(ask["decisions_template"]),
                                 "spec": SPEC}), cfg)  # fmt: skip
    assert pending(graph, cfg)["stage"] == "design"
    return graph, cfg


def test_an_audit_override_needs_a_reason(synthetic, nct03872011_study):
    _, con = synthetic
    graph, cfg = _to_audit(con, nct03872011_study)
    with pytest.raises(ValueError, match="needs a reason"):
        graph.invoke(Command(resume={"reviewer": "Dr Test", "override_audit": {"reason": " "}}),
                     cfg)  # fmt: skip


def test_repeated_audit_failures_stop_the_run(synthetic, nct03872011_study):
    """Approving a failed design without changing it re-compiles and fails again; after
    MAX_AUDIT_ROUNDS failures the run stops with the findings in the report."""
    from agentic_tte.graph.replay import MAX_AUDIT_ROUNDS

    _, con = synthetic
    graph, cfg = _to_audit(con, nct03872011_study)
    for _ in range(MAX_AUDIT_ROUNDS - 1):
        graph.invoke(Command(resume={"reviewer": "Dr Test"}), cfg)
    state = graph.get_state(cfg).values
    assert pending(graph, cfg) is None and state["status"] == "stopped"
    assert state["audit_rounds"] == MAX_AUDIT_ROUNDS and "analysis" not in state
    assert "failed the audit" in state["report"] and "A-f" in state["report"]


def test_auto_approve_can_stop_on_a_failed_audit(synthetic, nct03872011_study):
    _, con = synthetic
    graph = build_replay(con, llm=ScriptedClient(_respond, max_retries=1),
                         context=DataContext(data_classification="synthetic"),
                         auto=_auto(audit="stop"))  # fmt: skip
    state = graph.invoke({"study": nct03872011_study})
    assert state["status"] == "stopped" and "analysis" not in state
    assert "audit: failed A-f" in state["report"]
    assert state["stop_reason"].startswith("the design failed the audit: ")  # item 41, F3
    assert "A-f" in state["stop_reason"]
