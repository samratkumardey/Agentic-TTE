"""Replay as a LangGraph workflow (PLAN.md §3, §13; Phase 2 exit criterion).

    draft -> [repair] -> [clinician] -> design_review* -> propose_concepts -> concept_review*
          -> compile -> audit -> [fail: back to design_review*] -> gate
          -> [red: report, stop] [amber: gate_review*] -> balance
          -> [flagged: balance_advice -> design_review*] -> analyze -> report -> signoff*

``[repair]`` runs only when the graph is built with ``repair=True``: the Repair agent
(``agentic_tte.agents.repair``) applies fixed, recorded rules to the draft (arms, amendment
text, values the compiler cannot compile), using the trial's published ``contrast`` for the
arms only, and flags what the rules cannot decide (SCORING.md Phase 3 item 33). Its changes are
a new protocol version (created by the Repair agent) and its report is shown at design review
and in the report.

``[clinician]`` runs only when the graph is built with ``literature`` (or ``clinician_sheet``,
a sheet the Clinician already wrote for this trial, e.g. a scored run's): the Clinician agent
(``agentic_tte.agents.clinician``) proposes baseline confounders with cited passages, as a new
protocol version (origin ``agent``), unless the protocol already names confounders. Its sheet
is shown at design review, where the reviewer approves the list or replaces it.

With ``surrogates=True``, the Clinician also answers the Informatician after concept search:
for each eligibility concept or confounder with no vocabulary match it proposes a stand-in
variable (``agentic_tte.agents.surrogates``), whose concept IDs come from the vocabulary. The
proposals are pre-filled in the concept-review decisions as ``surrogate`` with their rationale
and limitation; the reviewer keeps, changes or rejects them.

``balance`` is the Statistician's covariate balance check, from treatment and confounders only
(no outcome). With ``balance_advice=True``, confounders it flags (SMD after weighting >= 0.1,
or often missing) go to the Clinician (``agentic_tte.agents.balance_advice``), which sees the
balance aggregates only and advises keep, drop or replace. Advice that changes the set goes to
design review as a proposed confounder list: applying it re-runs concepts, compile, audit,
gate and balance; declining it goes on to the analysis with the imbalance reported. The
Supervisor caps the rounds (``Budget.max_balance_rounds``).

``*`` marks a human review. Each one is a LangGraph ``interrupt()``: the run stops, its state is
saved by the checkpointer, and it resumes with the reviewer's answer
(``Command(resume=...)``):
- design_review: the drafted protocol. The answer can change protocol elements and name the
  confounders. Any change makes a new protocol version (created by the user). When the
  Protocol Auditor has failed the design, the review shows its findings; the answer either
  changes the design (it is compiled and audited again) or overrides the failed checks with
  ``{"override_audit": {"reason": "..."}}``, which is recorded and shown in the report. If the
  new design has no new concepts, it goes straight back to compile; otherwise its concepts
  are proposed and reviewed again.
- concept_review: the concept-set review sheet, a decisions file to fill in, and the compile
  spec (time zero and anchors as concept sets). Answer ``{"decisions": ..., "spec": ...}``.
- gate_review: only when the gate is amber. Answer ``{"proceed": bool, "reviewer": ...}``.
- signoff: the report of an analysed run. Answer ``{"approve": bool, "reviewer": ...,
  "note": ...}``: status ``signed_off``, or ``returned`` with the note.

Every review is recorded (``reviews``: stage, reviewer, automatic or not, time, decision) and
listed in the report. ``AutoApprove`` answers chosen reviews by a fixed policy, for batch
benchmarking: such a run is labelled as auto-approved at the top of its report, its sign-off
gives status ``auto_approved`` (never ``signed_off``), and it is not for clinical use.

The Protocol Auditor (``agentic_tte.agents.auditor``) runs after compile and before the gate:
the design is checked before any data-quality question. ``MAX_AUDIT_ROUNDS`` failed rounds
without an override stop the run. Under ``AutoApprove`` a failed audit is overridden
automatically (``audit="override"``, labelled in the report) or stops the run
(``audit="stop"``).

The LLM is used only by the Trialist, on registry text, and by the Clinician, on registry
text, result-blind abstracts and the names of unmapped concepts. The database connection is
closed over when the graph is built, never put in the state. The state holds the protocol,
concept sets, SQL and aggregates (suppressed counts, estimates): no patient rows.

The Supervisor (``agentic_tte.agents.supervisor``) is a node: every other node returns to it,
and it picks the next one by a fixed policy, enforces the loop caps and budgets (``Budget``:
audit rounds, design reviews, concept rounds, LLM requests, steps) and records each route
with its reason (``routes``, shown in the report). A cap that is reached stops the run.
"""

from __future__ import annotations

import operator
from datetime import UTC, datetime
from typing import Annotated, Any, Literal, TypedDict

from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt
from pydantic import BaseModel, Field

from agentic_tte.agents.auditor import audit, data_summary
from agentic_tte.agents.supervisor import Budget, Supervisor
from agentic_tte.omop.attrition import attrition
from agentic_tte.omop.compiler import CompiledCohort, CompileSpec, compile_protocol, spec_template
from agentic_tte.omop.concept_sets import (
    ConceptSetBook,
    apply_decisions,
    apply_to_protocol,
    decisions_template,
    propose,
    review_sheet,
)
from agentic_tte.omop.gate import DataContext, run_gate
from agentic_tte.protocol import ConceptRef, Origin, TargetTrialProtocol, new_version


class ReplayState(TypedDict, total=False):
    nct_id: str
    study: dict  # a registry record, instead of fetching nct_id
    protocol: dict  # current version (JSON)
    versions: Annotated[list[dict], operator.add]  # every version, in order
    book: dict
    spec: dict
    compiled: dict
    attrition: dict  # public (suppressed)
    attrition_md: str
    gate: dict
    gate_md: str
    analysis: dict
    analysis_md: str
    audit: dict  # the latest Protocol Auditor report
    audit_md: str
    audit_rounds: int  # failed audits so far
    audit_override: dict  # {"checks": [...], "reason": ..., "reviewer": ..., "auto": bool}
    autonomy_md: str  # the autonomous rules' choices (concepts from the data, time zero)
    rulebook_md: str  # the secondary arm's rule book: what it decided and flagged (item 38)
    repair: dict  # the Repair agent's report (rules applied, flags)
    repair_md: str
    clinician: dict  # the Clinician's confounder sheet
    clinician_md: str
    surrogates: dict  # the Clinician's surrogate answers to unmapped concepts
    surrogates_md: str
    report: str
    status: str  # running, blocked, stopped, done, signed_off, returned, auto_approved
    log: Annotated[list[str], operator.add]
    reviews: Annotated[list[dict], operator.add]  # audit trail of every review
    last: str  # the node that just ran (for the Supervisor)
    routes: Annotated[list[dict], operator.add]  # the Supervisor's decisions, with reasons
    steps: int
    visits: dict  # node -> times routed to
    llm_calls: Annotated[int, operator.add]  # LLM requests made (cache hits excluded)
    llm_tokens: Annotated[int, operator.add]
    stop_reason: str  # why the Supervisor stopped the run
    balance: dict  # the Statistician's balance check (no outcomes)
    balance_md: str
    balance_advice: dict  # the Clinician's advice on the flagged confounders
    balance_advice_md: str
    balance_pending: bool  # advice with changes waits for design review
    balance_kept: bool  # the reviewer declined the advice: go on to the analysis


Stage = Literal["design", "concepts", "gate", "signoff"]
AUTO_REVIEWER = "auto-approve (benchmark; no human review)"
MAX_AUDIT_ROUNDS = Budget().max_audit_rounds


class AutoApprove(BaseModel):
    """A fixed answer policy for batch benchmarking. It replaces human judgement, so every
    use is recorded and shown, and an auto-approved report is never "signed off".

    - design: approve, with ``design`` (e.g. confounders, changes) applied as given;
    - concepts: approve every vocabulary proposal, mark the rest unmappable, apply
      ``overrides`` (decisions by key); ``spec`` (time zero, anchors) must be given;
    - gate: proceed on amber if ``proceed_on_amber``;
    - signoff: approve if ``sign_off``;
    - a failed Protocol Auditor: ``audit="override"`` accepts the findings (labelled in the
      report), ``"stop"`` ends the run;
    - with ``spec`` left out and the graph built with ``autonomy``, time zero is set by rule
      (``agents.autonomy.time_zero_spec``);
    - the Clinician's surrogate proposals: kept only if ``accept_surrogates`` (labelled in the
      note), otherwise unmappable;
    - the Clinician's balance advice at design review: applied only if ``accept_balance``
      (labelled), otherwise declined."""

    stages: set[Stage] = Field(default_factory=lambda: {"design", "concepts", "gate",
                                                        "signoff"})  # fmt: skip
    reviewer: str = AUTO_REVIEWER
    design: dict = Field(default_factory=dict)
    spec: dict | None = None
    overrides: dict[str, dict] = Field(default_factory=dict)
    proceed_on_amber: bool = True
    sign_off: bool = True
    audit: Literal["override", "stop"] = "override"
    accept_surrogates: bool = False
    accept_balance: bool = False
    autonomous: bool = False  # the primary arm (SCORING.md item 34): time zero by rule

    def answer(self, stage: Stage, payload: dict) -> dict:
        if stage == "design" and payload.get("balance"):
            if self.accept_balance:
                return {"confounders": payload["proposed_confounders"], "reviewer": self.reviewer,
                        "note": "auto: Clinician balance advice applied unreviewed"}
            return {"reviewer": self.reviewer, "note": "auto: Clinician balance advice declined"}
        if stage == "design":
            return {**self.design, "reviewer": self.reviewer}
        if stage == "concepts":
            if self.spec is None and not self.autonomous:
                raise ValueError("auto-approving concepts needs a compile spec (time zero), "
                                 "or autonomous=True (time zero by rule)")
            decisions = {}
            for key, d in payload["decisions_template"]["decisions"].items():
                if key in self.overrides:
                    decisions[key] = self.overrides[key]
                elif d["action"] == "approve":
                    decisions[key] = {"action": "approve", "concept_ids": d["concept_ids"],
                                      "note": "auto: vocabulary proposal accepted"}
                elif d["action"] == "surrogate" and self.accept_surrogates:
                    decisions[key] = {**d, "note": "auto: Clinician surrogate accepted "
                                                   "unreviewed. " + (d.get("note") or "")}
                elif d["action"] == "surrogate":
                    decisions[key] = {"action": "unmappable",
                                      "note": "auto: Clinician surrogate not accepted unreviewed"}
                else:
                    decisions[key] = {"action": "unmappable",
                                      "note": "auto: no vocabulary proposal"}
            return {"decisions": {"reviewer": self.reviewer, "decisions": decisions},
                    "spec": self.spec}
        if stage == "gate":
            return {"proceed": self.proceed_on_amber, "reviewer": self.reviewer,
                    "note": "auto: amber accepted" if self.proceed_on_amber else "auto: stop"}
        return {"approve": self.sign_off, "reviewer": self.reviewer,
                "note": "auto-approved for benchmarking; not reviewed by a person"}


def _confounders(cc: CompiledCohort) -> list[str]:
    return [c for c in cc.frame_columns[1:]
            if c not in ("treated", "treat_start", "time", "event", "end_reason")]


def _p(state: ReplayState) -> TargetTrialProtocol:
    return TargetTrialProtocol.model_validate(state["protocol"])


def _version(p: TargetTrialProtocol, why: str) -> dict:
    d = p.model_dump(mode="json")
    return {"protocol": d, "versions": [d], "log": [f"protocol v{p.version}: {why}"]}


def _record(stage: str, answer: dict, auto: bool | str, decision: str) -> dict:
    """``auto``: True (AutoApprove, no person), "rule" (the rule book decided, item 38) or
    False (a person answered; with the rule book, the flags and the person's reasons)."""
    who = answer.get("reviewer") or (answer.get("decisions") or {}).get("reviewer")
    note = answer.get("note") or ""
    reasons = answer.get("rulebook_reasons") or {}
    if reasons:
        decision += " (rule-book flags: " + ", ".join(reasons) + ")"
        note = "; ".join([*(f"{k}: {v}" for k, v in reasons.items()), *([note] if note else [])])
    return {"stage": stage, "reviewer": who or "reviewer", "auto": auto, "decision": decision,
            "note": note, "at": datetime.now(UTC).isoformat(timespec="seconds")}


def build_replay(con, *, llm=None, ctgov=None, context: DataContext | None = None,
                 design_hr: float | None = None, checkpointer=None,
                 auto: AutoApprove | None = None, abbreviations=None,
                 n_bootstrap: int = 0, literature=None, surrogates: bool = False,
                 budget: Budget | None = None, balance_advice: bool = False,
                 s8: bool = False, clinician_sheet=None,
                 clinician_source: str | None = None, repair: bool = False,
                 contrast: str | None = None, autonomy: bool = False,
                 rulebook: bool = False, pipeline: str = "v1"):  # fmt: skip
    """Compile the Replay graph over an open OMOP connection. A checkpointer is needed for
    the human reviews (``InMemorySaver`` in tests, ``SqliteSaver`` for the CLI); with
    ``auto`` covering every stage, the run needs none. ``abbreviations``: an
    ``AbbreviationList`` whose approved entries the concept search may expand.
    ``n_bootstrap``: resamples for the risk-measure CIs (eval/SCORING.md R4: 500 for scored
    runs; 0 skips them). ``literature``: a result-blind ``Literature`` for the trial; with it,
    the Clinician proposes the confounders before design review. ``surrogates``: the
    Clinician proposes stand-ins for concepts the vocabulary cannot map (needs ``llm``).
    ``budget``: the Supervisor's loop caps and LLM budget (defaults: ``Budget()``).
    ``balance_advice``: the Clinician advises on confounders the balance check flags (needs
    ``llm``). ``s8``: the gate applies the pre-registered S8 threshold; below it at the first
    gate the trial leaves the agreement set (status ``excluded_s8``), and below it at a later
    gate (after a design change) the run is blocked, which counts as a failure (R4).
    ``clinician_sheet``: a ``ConfounderSheet`` the Clinician already wrote for this trial, used
    instead of a new call (no LLM needed); ``clinician_source`` names it in the log.
    ``repair``: the Repair agent's rules run on the draft before design review; ``contrast``
    is the trial's published comparison ("A vs B"), used only to pick the arms.
    ``autonomy``: the autonomous arm's rules (SCORING.md item 34): concept proposals with no
    records in the data move to candidates that have them (``choose_in_data``), and a concept
    answer without a compile spec gets time zero from ``time_zero_spec``.
    ``rulebook``: the secondary arm (SCORING.md item 38): the design, concept, gate and sign-off
    reviews are answered by ``agents.rulebook``; a stage with flags pauses for the user, who
    answers them with a reason each. Needs ``autonomy`` (data-v2 and tz-v1 are its start).
    ``pipeline``: "v1" (the default, items 33 to 38, unchanged) or "v2" (SCORING item 39): the
    data rules are data-v3, the compile spec is compiler-v2 with the standard severity set
    (``omop.severity``, resolved from the vocabulary at compile time) and its grace-period
    values, the analysis is statistician-v2's S-MI primary (``analyze_mi``), and the rule book
    is rulebook-v2."""
    context = context or DataContext()
    if pipeline not in ("v1", "v2"):
        raise ValueError(f"unknown pipeline {pipeline!r}")
    v2 = pipeline == "v2"
    if v2:
        from agentic_tte.agents.rulebook import RULES_VERSION_V2 as RB_RULES
    else:
        from agentic_tte.agents.rulebook import RULES_VERSION as RB_RULES
    if rulebook and (auto is not None or not autonomy):
        raise ValueError("the rule book needs autonomy=True and no AutoApprove policy")
    with_clinician = literature is not None or clinician_sheet is not None
    sup = Supervisor(budget, clinician=with_clinician, balance_advice=balance_advice,
                     repair=repair,
                     llm_nodes={"draft", "clinician"}
                     | ({"propose_concepts"} if surrogates else set())
                     | ({"balance_advice"} if balance_advice else set()))  # fmt: skip

    def review(stage: Stage, payload: dict, rule=None) -> tuple[dict, bool | str]:
        if auto is not None and stage in auto.stages:
            return auto.answer(stage, payload), True
        if rule is not None:
            from agentic_tte.agents.rulebook import check_reasons

            if not rule.flags:
                return rule.answer, "rule"
            flags = [f.model_dump(mode="json") for f in rule.flags]
            payload = {**payload, "rulebook": {
                "version": rule.rules, "answer": rule.answer, "flags": flags,
                "md": rule.to_markdown(), **({"spec": payload.pop("rulebook_spec")}
                                             if "rulebook_spec" in payload else {})}}
            payload["ask"] = ("The rule book flagged " + ", ".join(f["id"] for f in flags)
                              + ". Answer them, starting from the rule-written answer, and give "
                              "a reason for each flag in rulebook.json.")  # fmt: skip
            answer = interrupt(payload) or {}
            missing = check_reasons(flags, answer.get("rulebook_reasons"))
            if missing:
                raise ValueError(f"no reason given for the rule-book flags {missing}")
            return answer, False
        return interrupt(payload) or {}, False

    def _rb_gate():
        from agentic_tte.agents import rulebook as rb

        return rb.gate(RB_RULES)

    def rule_md(state: ReplayState, rule) -> dict:
        return {"rulebook_md": (state.get("rulebook_md") or "") + rule.to_markdown() + "\n"}

    def draft(state: ReplayState) -> dict:
        if state.get("protocol"):
            p = _p(state)
            return {**_version(p, "given"), "status": "running"}
        from agentic_tte.agents import Trialist

        if llm is None:
            raise ValueError("drafting needs an LLM client (or pass a protocol)")
        t = Trialist(llm, ctgov)
        p = t.draft_from_study(state["study"]) if state.get("study") else t.draft(state["nct_id"])
        return {**_version(p, f"drafted by the Trialist ({llm.model})"), "status": "running"}

    def repair_node(state: ReplayState) -> dict:
        from agentic_tte.agents.repair import RULES_VERSION, repair_design

        p = _p(state)
        changes, rep = repair_design(p, contrast)
        out = {"repair": rep.model_dump(mode="json"), "repair_md": rep.to_markdown()}
        msg = f"{len(rep.repairs)} repair(s), {len(rep.flagged)} flag(s)"
        if not changes:
            return {**out, "log": [f"Repair agent ({RULES_VERSION}): no change; {msg}"]}
        v = new_version(p, created_by=f"Repair agent ({RULES_VERSION})",
                        notes=f"repaired {', '.join(sorted(changes))}: {msg}", **changes)
        return {**out, **_version(v, f"repaired by the Repair agent ({RULES_VERSION}): {msg}")}

    def clinician(state: ReplayState) -> dict:
        from agentic_tte.agents.clinician import Clinician

        p = _p(state)
        if p.assignment.confounders:
            return {"log": ["Clinician skipped: the protocol already names confounders"]}
        if clinician_sheet is not None:
            if clinician_sheet.nct_id != p.source.nct_id:
                raise ValueError(f"the Clinician sheet is for {clinician_sheet.nct_id}, the "
                                 f"protocol for {p.source.nct_id}")
            sheet, by = clinician_sheet, (f"{clinician_sheet.model}, "
                                          f"{clinician_sheet.prompt_version}, from "
                                          f"{clinician_source or 'an existing sheet'}")
        elif llm is None:
            raise ValueError("the Clinician needs an LLM client")
        else:
            sheet, by = Clinician(llm).propose(p, literature), llm.model
        refs = [r.model_dump(mode="json") for r in sheet.refs()]
        v = new_version(p, created_by=f"Clinician ({by})",
                        notes=f"confounders proposed ({len(refs)})",
                        assignment={**p.assignment.model_dump(mode="json"), "confounders": refs,
                                    "origin": Origin.AGENT.value})  # fmt: skip
        cited = sum(i.status == "cited" for i in sheet.items)
        return {**_version(v, f"confounders proposed by the Clinician ({len(refs)}, {cited} "
                              f"cited, {len(sheet.dropped)} dropped by the checks)"),
                "clinician": sheet.model_dump(mode="json"), "clinician_md": sheet.to_markdown()}

    def design_review(state: ReplayState) -> dict:
        p = _p(state)
        overridden = (state.get("audit_override") or {}).get("checks") or []
        failed = [c for c in (state.get("audit") or {}).get("failed") or []
                  if c not in overridden]  # checks already overridden need no new answer
        payload = {
            "stage": "design",
            "protocol": state["protocol"],
            "completeness": p.completeness(),
            "element_status": {k: str(v) for k, v in p.element_status().items()},
            "ask": "Approve with {\"reviewer\": \"...\"}, or also change elements: "
                   "{\"changes\": {field: value}, \"confounders\": [{\"name\", \"domain\"}]}",
        }  # fmt: skip
        if state.get("repair_md"):
            payload["repair"] = state["repair_md"]
        if state.get("clinician_md"):
            payload["clinician"] = state["clinician_md"]
            payload["ask"] += (". The confounders are the Clinician's proposal: approving keeps "
                               "them, \"confounders\" replaces them.")
        pending_advice = bool(state.get("balance_pending")) and not failed
        if pending_advice:
            from agentic_tte.agents.balance_advice import BalanceSheet

            sheet = BalanceSheet.model_validate(state["balance_advice"])
            payload["balance"] = state["balance_md"] + "\n" + state["balance_advice_md"]
            payload["proposed_confounders"] = sheet.confounders(p)
            payload["ask"] = ("The Statistician flagged confounders and the Clinician advises "
                              "changes. Apply them with {\"confounders\": <proposed_confounders, "
                              "edited as you see fit>, \"reviewer\": \"...\"}, or approve "
                              "without changes to keep the set and report the imbalance.")
        if failed:
            payload["audit"] = state["audit_md"]
            payload["ask"] = ("The Protocol Auditor failed checks " + ", ".join(failed) + ". "
                              "Change the design ({\"changes\": ...}), or override with "
                              "{\"override_audit\": {\"reason\": \"...\"}, \"reviewer\": \"...\"}")
        rule, extra = None, {}
        if rulebook:
            from agentic_tte.agents import rulebook as rb

            rule = rb.design(p, repair=state.get("repair"), failed_checks=failed,
                             balance_confounders=payload.get("proposed_confounders")
                             if pending_advice else None, rules=RB_RULES)  # fmt: skip
            extra = rule_md(state, rule)
        answer, is_auto = review("design", payload, rule)
        if rule is not None and rule.flags:  # the user's answer starts from the rule answer
            answer = {**answer, "changes": {**(rule.answer.get("changes") or {}),
                                            **(answer.get("changes") or {})}}  # fmt: skip
        if failed and answer.get("override_audit"):
            reason = (answer["override_audit"] or {}).get("reason") or ""
            if not reason.strip():
                raise ValueError("overriding the Protocol Auditor needs a reason")
            who = answer.get("reviewer") or "reviewer"
            return {**extra,
                    "audit_override": {"checks": sorted({*overridden, *failed}), "reason": reason,
                                       "reviewer": who, "auto": is_auto},
                    "reviews": [_record("design", {**answer, "note": reason}, is_auto,
                                        "audit overridden: " + ", ".join(failed))],
                    "log": [f"audit checks {', '.join(failed)} overridden by {who}"]}
        changes = dict(answer.get("changes") or {})
        if answer.get("confounders") is not None:
            refs = [ConceptRef.model_validate(c).model_dump(mode="json")
                    for c in answer["confounders"]]
            changes["assignment"] = {**p.assignment.model_dump(mode="json"), "confounders": refs,
                                     "origin": Origin.USER.value}  # fmt: skip
        what = ("changed " + ", ".join(sorted(changes))) if changes else "approved as drafted"
        rec = {**extra, "reviews": [_record("design", answer, is_auto, what)]}
        if pending_advice:
            what = "balance advice applied" if changes else "balance advice declined"
            rec = {**extra, "reviews": [_record("design", answer, is_auto, what)],
                   "balance_pending": False, "balance_kept": not changes}
        if not changes:
            return {**rec, "log": [f"design approved by {answer.get('reviewer') or 'reviewer'}"]}
        v = new_version(p, created_by=answer.get("reviewer") or "user",
                        notes="design review: " + ", ".join(sorted(changes)), **changes)
        return {**_version(v, f"design review {what}"), **rec}

    def propose_concepts(state: ReplayState) -> dict:
        p = _p(state)
        book = propose(con, p, abbreviations=abbreviations)
        out = {"book": book.model_dump(mode="json"), "log": [f"concepts proposed: "
                                                             f"{book.summary()}"]}  # fmt: skip
        if autonomy:
            from agentic_tte.agents.autonomy import (
                DATA_RULES,
                DATA_RULES_V3,
                check_visits,
                choose_in_data,
            )

            check_visits(con)
            book, notes = choose_in_data(con, book, p, rules=DATA_RULES_V3 if v2 else DATA_RULES)
            out |= {"book": book.model_dump(mode="json"),
                    "autonomy_md": notes.to_markdown("Concepts chosen from the data"),
                    "log": [*out["log"], f"data rules ({notes.rules}): {len(notes.notes)} "
                                         f"change(s); now {book.summary()}"]}  # fmt: skip
        if surrogates:
            from agentic_tte.agents.surrogates import Surrogates

            if llm is None:
                raise ValueError("surrogate proposals need an LLM client")
            sheet = Surrogates(llm).propose(p, book, con, abbreviations)
            n = sum(i.status == "suggested" for i in sheet.items)
            out |= {"surrogates": sheet.model_dump(mode="json"),
                    "surrogates_md": sheet.to_markdown(),
                    "log": [*out["log"], f"Clinician surrogates: {n} suggested for "
                                         f"{len(sheet.items)} unmapped concepts"]}  # fmt: skip
        return out

    def concept_review(state: ReplayState) -> dict:
        book = ConceptSetBook.model_validate(state["book"])
        p = _p(state)
        template = decisions_template(book)
        payload = {
            "stage": "concepts",
            "review_sheet": review_sheet(book),
            "decisions_template": template,
            "spec_template": spec_template(p),
            "book": book.model_dump(mode="json"),  # each set's domain, for `concepts counts`
            "ask": "Answer {\"decisions\": <filled decisions file>, \"spec\": <compile spec>}",
        }  # fmt: skip
        if state.get("surrogates_md"):
            from agentic_tte.agents.surrogates import SurrogateSheet

            template["decisions"].update(
                SurrogateSheet.model_validate(state["surrogates"]).decisions())
            payload["surrogates"] = state["surrogates_md"]
            payload["ask"] += (". Entries with action \"surrogate\" are the Clinician's "
                               "proposals: keep, change or replace them.")
        rule, rmd = None, {}
        if rulebook:
            from agentic_tte.agents import rulebook as rb
            from agentic_tte.agents.autonomy import time_zero_spec

            rule = rb.concepts(con, p, book, template, rules=RB_RULES)
            rmd = rule_md(state, rule)
            if rule.flags:  # tz-v1's spec for the rule decisions, for spec.json
                payload["rulebook_spec"] = time_zero_spec(p, apply_decisions(
                    book, rule.answer["decisions"]).gate_sets(), version=pipeline)[0]
        answer, is_auto = review("concepts", payload, rule)
        if rule is not None and rule.flags and not any(f.rule == "RB-D2" for f in rule.flags):
            answer = {**answer, "spec": None}  # tz-v1 again, on the user's final sets
        reviewed = apply_decisions(book, answer["decisions"])
        extra = {}
        if answer.get("spec") is None:
            if not autonomy:
                raise ValueError("the concept answer needs a compile spec (time zero)")
            from agentic_tte.agents.autonomy import time_zero_spec

            answer["spec"], tz = time_zero_spec(p, reviewed.gate_sets(), version=pipeline)
            extra = {"autonomy_md": (state.get("autonomy_md") or "")
                     + tz.to_markdown("Time zero by rule"),
                     "log": [f"time zero by rule ({tz.rules}): "
                             f"{len(answer['spec']['time_zero_after'])} event(s)"]}  # fmt: skip
        spec = CompileSpec.model_validate({**answer["spec"], "concept_sets": {
            **reviewed.gate_sets(), **(answer["spec"].get("concept_sets") or {})}})
        v = apply_to_protocol(p, reviewed)
        out = _version(v, f"concept sets reviewed: {reviewed.summary()}")
        return {**out, **extra, **rmd, "log": [*out["log"], *extra.get("log", [])],
                "book": reviewed.model_dump(mode="json"), "spec": spec.model_dump(mode="json"),
                "reviews": [_record("concepts", answer, is_auto, str(reviewed.summary()))]}

    def compile_node(state: ReplayState) -> dict:
        spec = CompileSpec.model_validate(state["spec"])
        tables = {r[0].lower() for r in con.execute(
            "SELECT table_name FROM information_schema.tables").fetchall()}  # fmt: skip
        spec = spec.model_copy(update={"descendants": "concept_ancestor" in tables})
        log = []
        if v2:  # compiler-v2 with the standard severity set (item 39, B2), from the vocabulary
            from agentic_tte.omop.severity import resolve

            sev = resolve(con)
            spec = spec.model_copy(update={"version": "v2", "severity": sev})
            log.append(f"compiler-v2 with severity set {sev.rules}: "
                       + ", ".join(sorted(k for k in sev.items if not k.startswith("sofa_")))
                       + ", sofa")  # fmt: skip
        cc = compile_protocol(_p(state), spec)
        n = {s: sum(c.status == s for c in cc.criteria)
             for s in ("compiled", "not_compiled", "not_emulable")}  # fmt: skip
        return {"compiled": cc.model_dump(mode="json"), "log": [*log, f"compiled: {n}"]}

    def audit_node(state: ReplayState) -> dict:
        cc = CompiledCohort.model_validate(state["compiled"])
        p = _p(state)
        summary = data_summary(con, p, cc.spec, cc)
        ids = sorted({i for k, v in cc.spec.concept_sets.items() if k.startswith("T:") for i in v})
        try:  # A-j: the treatment concepts' names, from the vocabulary
            names = dict(con.execute(f"SELECT concept_id, concept_name FROM concept WHERE "
                                     f"concept_id IN ({', '.join(map(str, ids))})").fetchall())
        except Exception:  # noqa: BLE001 - no vocabulary: A-j reports that it could not check
            names = None
        surrogates = {x["key"] for x in (state.get("book") or {}).get("sets", [])
                      if x.get("status") == "surrogate"}
        rep = audit(p, cc.spec, compiled=cc, summary=summary,
                    concept_names=names if ids and names else None, surrogate_keys=surrogates)
        out = {"audit": {**rep.model_dump(mode="json"), "failed": rep.failed},
               "audit_md": rep.to_markdown(), "log": [
                   "audit: passed" if rep.passed else f"audit: failed {', '.join(rep.failed)}"]}
        if rep.passed:
            return out
        ov = state.get("audit_override") or {}
        if set(rep.failed) <= set(ov.get("checks") or []):
            out["log"] = [f"audit: failed {', '.join(rep.failed)}, overridden by "
                          f"{ov.get('reviewer')}: {ov.get('reason')}"]
            return out
        if auto is not None and "design" in auto.stages:
            if auto.audit == "stop":  # SCORING item 41, F3: the reason is recorded
                return {**out, "status": "stopped",
                        "stop_reason": f"the design failed the audit: {', '.join(rep.failed)}"}
            reason = "auto: audit findings accepted for benchmarking; not reviewed by a person"
            rec = {"reviewer": auto.reviewer, "note": reason}
            return {**out, "audit_override": {"checks": rep.failed, "reason": reason,
                                              "reviewer": auto.reviewer, "auto": True},
                    "reviews": [_record("audit", rec, True,
                                        "audit overridden: " + ", ".join(rep.failed))]}
        out["audit_rounds"] = (state.get("audit_rounds") or 0) + 1  # the Supervisor caps it
        return out

    def gate(state: ReplayState) -> dict:
        cc = CompiledCohort.model_validate(state["compiled"])
        p = _p(state)
        rep = attrition(con, cc)
        report = run_gate(con, p, concept_sets=cc.spec.concept_sets, context=context,
                          attrition=rep, design_hr=design_hr, s8=s8, compiled=cc)  # fmt: skip
        out = {"attrition": rep.public(), "attrition_md": rep.to_markdown(),
               "gate": report.model_dump(mode="json"), "gate_md": report.to_markdown(),
               "log": [f"gate: {report.overall}"]}  # fmt: skip
        if report.blocks_run:
            out["status"] = "blocked"
            red = [c for c in report.checks if c.status == "red"]
            first = (state.get("visits") or {}).get("gate", 0) <= 1
            if first and [c.id for c in red] == ["feasibility"] \
                    and red[0].values.get("s8") == "not met":  # fmt: skip
                out["status"] = "excluded_s8"
                out["log"] = out["log"] + ["S8 not met at the first gate: the trial leaves the "
                                           "agreement set (eval/SCORING.md R3)"]
        return out

    def gate_review(state: ReplayState) -> dict:
        answer, is_auto = review("gate", {"stage": "gate", "gate": state["gate_md"],
                            "attrition": state["attrition_md"],
                            "ask": "Amber: proceed with these limitations? "
                                   "{\"proceed\": true|false, \"reviewer\": \"...\", "
                                   "\"note\": \"...\"}"},
                                 _rb_gate() if rulebook else None)  # fmt: skip
        who = answer.get("reviewer") or "reviewer"
        if not answer.get("proceed"):
            note = answer.get("note") or answer.get("reason") or ""
            return {"status": "stopped", "log": [f"stopped at the gate by {who}"],
                    "stop_reason": f"stopped at the gate by {who}" + (f": {note}" if note else ""),
                    "reviews": [_record("gate", answer, is_auto, "stop")]}
        return {"log": [f"gate limitations accepted by {who}: {answer.get('note') or ''}"],
                "reviews": [_record("gate", answer, is_auto, "proceed")]}

    def balance_node(state: ReplayState) -> dict:
        from agentic_tte.agents.statistician import balance

        cc = CompiledCohort.model_validate(state["compiled"])
        if cc.frame_sql is None:
            return {"balance": {}, "balance_md": "", "log": ["balance skipped: no analysis frame"]}
        frame = con.execute(cc.frame_sql).df()  # only treated and the confounders are read
        rep = balance(frame, _confounders(cc))
        del frame
        flags = ", ".join(rep.flagged) or "none"
        return {"balance": rep.model_dump(mode="json"), "balance_md": rep.to_markdown(),
                "log": [f"balance: flagged {flags}"]}

    def balance_advice_node(state: ReplayState) -> dict:
        from agentic_tte.agents.balance_advice import BalanceAdvisor
        from agentic_tte.agents.statistician import BalanceReport

        if llm is None:
            raise ValueError("the Clinician's balance advice needs an LLM client")
        sheet = BalanceAdvisor(llm).advise(_p(state), BalanceReport.model_validate(
            state["balance"]))  # fmt: skip
        n = sum(i.action != "keep" for i in sheet.items)
        return {"balance_advice": sheet.model_dump(mode="json"),
                "balance_advice_md": sheet.to_markdown(), "balance_pending": sheet.changes,
                "log": [f"Clinician balance advice: {n} change(s) for {len(sheet.items)} "
                        "flagged confounders"]}  # fmt: skip

    def analyze_node(state: ReplayState) -> dict:
        from agentic_tte.agents.statistician import analyze, analyze_mi

        cc = CompiledCohort.model_validate(state["compiled"])
        if cc.frame_sql is None:
            return {"log": ["analysis skipped: no analysis frame (" + "; ".join(cc.frame_notes)
                            + ")"]}  # fmt: skip
        frame = con.execute(cc.frame_sql).df()  # stays here; only aggregates go to the state
        confounders = _confounders(cc)
        if v2:  # statistician-v2: S-MI primary with the grace-period values (item 39, B1, B2)
            tv = con.execute(cc.tv_sql).df() if cc.tv_sql else None
            res = analyze_mi(frame, _p(state), confounders=confounders,
                             horizon_days=cc.horizon_days, n_bootstrap=n_bootstrap,
                             active_comparator=cc.design == "active_comparator", tv=tv,
                             tv_covariates=cc.tv_columns[2:] if tv is not None else None)
            del tv
        else:
            res = analyze(frame, _p(state), confounders=confounders,
                          horizon_days=cc.horizon_days, n_bootstrap=n_bootstrap,
                          active_comparator=cc.design == "active_comparator")  # fmt: skip
        p = res.primary
        msg = f"primary {res.primary_method}: HR {p.hr:.3f} ({p.lower:.3f}-{p.upper:.3f})" \
            if p else "no estimate"  # fmt: skip
        return {"analysis": res.model_dump(mode="json"), "analysis_md": res.to_markdown(),
                "log": [msg]}

    def render(state: ReplayState, status: str, reviews: list[dict]) -> str:
        p = _p(state)
        cc = CompiledCohort.model_validate(state["compiled"]) if state.get("compiled") else None
        parts = [f"# Replay: {p.source.nct_id or p.protocol_id}"
                 + (f" — {p.source.title}" if p.source.title else ""), ""]
        autos = [r["stage"] for r in reviews if r["auto"] is True]
        if autos:
            parts += [f"> **AUTO-APPROVED BENCHMARK RUN.** No person reviewed: "
                      f"{', '.join(autos)}. Not for clinical use.", ""]
        if v2:
            parts += ["> **PIPELINE v2** (SCORING.md item 39): data-v3, compiler-v2 with the "
                      "standard severity set, statistician-v2 (S-MI primary, Crump trimming, "
                      "sequential clone-censor weights)"
                      + (", rulebook-v2" if rulebook else "") + ".", ""]  # fmt: skip
        if rulebook:
            parts += [f"> **RULE-GUIDED REVIEW** (secondary arm, {RB_RULES}, SCORING.md item 38): "
                      "the reviews were answered by fixed rules; the user answered only the "
                      "items the rules flagged, each with a reason. Investigator review "
                      "following rules, not clinician review.", ""]
        parts += [f"Status: **{status}**. Protocol v{p.version} (hash "
                  f"`{p.content_hash()[:12]}`); data classification "
                  f"{context.data_classification}.", "",
                  "## Reviews", "", "| Stage | Reviewer | Automatic | Decision | Note | Time |",
                  "|---|---|---|---|---|---|"]  # fmt: skip
        parts += [f"| {r['stage']} | {r['reviewer']} | "
                  f"{'rule' if r['auto'] == 'rule' else 'yes' if r['auto'] else 'no'} | "
                  f"{r['decision']} | {r['note'] or '–'} | {r['at']} |" for r in reviews]
        parts += ["", "## Run log", ""] + [f"- {m}" for m in state.get("log", [])]
        parts += ["", sup.to_markdown(state).rstrip()]
        if state.get("repair_md"):
            parts += ["", state["repair_md"].rstrip()]
        if state.get("autonomy_md"):
            parts += ["", state["autonomy_md"].rstrip()]
        if state.get("rulebook_md"):
            parts += ["", state["rulebook_md"].rstrip()]
        if state.get("clinician_md"):
            parts += ["", state["clinician_md"].rstrip()]
        if state.get("surrogates_md"):
            parts += ["", state["surrogates_md"].rstrip()]
        if state.get("audit_md"):
            parts += ["", state["audit_md"]]
            ov = state.get("audit_override")
            if ov:
                parts += [f"**Audit overridden** ({', '.join(ov['checks'])}) by {ov['reviewer']}"
                          + (" (automatic)" if ov.get("auto") else "") + f": {ov['reason']}"]
        if state.get("balance_md"):
            parts += ["", state["balance_md"].rstrip()]
        if state.get("balance_advice_md"):
            parts += ["", state["balance_advice_md"].rstrip()]
        if state.get("gate_md"):
            parts += ["", state["gate_md"].replace("# Data Support Gate", "## Data Support Gate")]
        if state.get("attrition_md"):
            parts += ["", state["attrition_md"].replace("# Attrition", "## Attrition")]
        if cc is not None:
            parts += ["", cc.to_markdown().replace("# Compiled cohort", "## Compiled cohort")
                      .replace("\n## ", "\n### ")]  # fmt: skip
        if state.get("analysis_md"):
            parts += ["", state["analysis_md"]]
        parts += ["", "## Limitations", "",
                  "- Accuracy against the trial's published result is not scored here.",
                  "- Criteria that were not compiled or applied are listed above; the cohort "
                  "is wider than the protocol by them."]  # fmt: skip
        return "\n".join(parts) + "\n"

    def report(state: ReplayState) -> dict:
        status = state.get("status") or "running"
        if status == "running":
            status = "done"
        return {"report": render(state, status, state.get("reviews", [])), "status": status}

    def signoff(state: ReplayState) -> dict:
        rule = None
        if rulebook:
            from agentic_tte.agents import rulebook as rb

            rule = rb.signoff(state["report"], RB_RULES)
        answer, is_auto = review("signoff", {
            "stage": "signoff", "report": state["report"],
            "ask": "Sign off the report? {\"approve\": true|false, \"reviewer\": \"...\", "
                   "\"note\": \"...\"}"}, rule)  # fmt: skip
        ok = bool(answer.get("approve"))
        status = ("auto_approved" if is_auto is True else "signed_off") if ok else "returned"
        rec = _record("signoff", answer, is_auto, "approve" if ok else "return")
        reviews = [*state.get("reviews", []), rec]
        return {"report": render(state, status, reviews), "status": status, "reviews": [rec],
                "log": [f"report {status} by {rec['reviewer']}"]}

    def node(name: str, fn):
        """Every node reports itself and its LLM use, then returns to the Supervisor."""

        def run(state: ReplayState) -> dict:
            calls = llm.usage.calls if llm is not None else 0
            tokens = (llm.usage.prompt_tokens + llm.usage.completion_tokens) if llm else 0
            out = fn(state) or {}
            if llm is not None:
                out["llm_calls"] = llm.usage.calls - calls
                out["llm_tokens"] = (llm.usage.prompt_tokens + llm.usage.completion_tokens
                                     - tokens)  # fmt: skip
            return {**out, "last": name}

        return run

    def supervisor(state: ReplayState) -> Command:
        route, update = sup.route(state)
        return Command(goto=END if route.to == "end" else route.to, update=update)

    nodes = {"draft": draft, "design_review": design_review,
             "propose_concepts": propose_concepts, "concept_review": concept_review,
             "compile": compile_node, "audit": audit_node, "gate": gate,
             "gate_review": gate_review, "balance": balance_node, "analyze": analyze_node,
             "report": report,
             "signoff": signoff}  # fmt: skip
    if repair:
        nodes["repair"] = repair_node
    if with_clinician:
        nodes["clinician"] = clinician
    if balance_advice:
        nodes["balance_advice"] = balance_advice_node
    g = StateGraph(ReplayState)
    g.add_node("supervisor", supervisor, destinations=(*nodes, END))
    for name, fn in nodes.items():
        g.add_node(name, node(name, fn))
        g.add_edge(name, "supervisor")
    g.add_edge(START, "supervisor")
    return g.compile(checkpointer=checkpointer)


def pending(graph, config: dict) -> Any | None:
    """The open review (the interrupt's payload), or None when the run is not waiting."""
    st = graph.get_state(config)
    return st.interrupts[0].value if st.interrupts else None


def result(state: dict) -> dict:
    """What a finished run hands to the Concordance agent (``result.json``): status, protocol
    version and hash, the arms' labels and component concepts, and the analysis aggregates.
    No patient rows."""
    p = TargetTrialProtocol.model_validate(state["protocol"]) if state.get("protocol") else None

    def names(comparator: bool) -> list[str]:
        if p is None:
            return []
        return [n for a in p.treatment_strategies if a.is_comparator == comparator
                for n in (a.label, *(c.concept.name for c in a.components))
                if n]  # fmt: skip

    return {"nct_id": (p.source.nct_id if p else None) or state.get("nct_id"),
            "status": state.get("status"), "stop_reason": state.get("stop_reason"),
            "protocol_version": p.version if p else None,
            "protocol_hash": p.content_hash() if p else None,
            "treatment": names(False), "comparator": names(True),
            "analysis": state.get("analysis")}  # fmt: skip
