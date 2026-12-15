---
name: tte-manuscript
description: Write or revise the Agentic-TTE manuscript (results, methods, figures, tables, algorithms, supplement). Use for any manuscript drafting, figure or table planning, or interpreting results for the paper.
---

# Writing the Agentic-TTE manuscript

## 1. What the paper claims (the user's framing, 2026-12-15)

The contribution is a **framework**: a multi-agent pipeline for target trial emulation behind a Data Support Gate. The paper's success is not the number of trials that agreed with their RCT.

The paper argues that the system can be **trusted on other trials and other data**, and shows why:
- **Component validity:** each agent does its job, against known truth.
- **Knowing when not to emulate:** the pipeline refuses what the data cannot support, for a stated reason.
- **Traceability:** every trial's path and stop reason is recorded and reported.
- **Reproducibility:** identical replicates, frozen versions, the no-change check.
- **Safety and blinding:** no patient rows to an LLM, suppression, S8, result-blind loops.
- **Portability:** generic OMOP checks; no rule names a trial, drug or database.

Rules for presenting results:
- **Report every trial:** success, failure, and whether it reached an estimate, with the reason. The per-trial ledger is `eval/trial_ledger.py`, giving `ledger_<run>.md/json`.
- **RCT agreement (R4) is a benchmark, not truth:** a secondary check, interpreted in context. Never headline "k of n agreed".
- **Interpret failures as information:** a correct refusal is a success of the gate and audit. A wrong pass or wrong refusal is a limitation, named and explained.
- **Keep project rules:** auto-approved and rule-decided reviews are never called clinician review. Development (core) and held-out (breadth) results stay apart. No accuracy number without the gold annotation. The scored results are final and are never rescored.

## 2. Architecture and agents (describe all of it in Methods; Fig. 1 and Algorithm 1)

### 2.1 Design principles, and why

- **One central object:** a typed, versioned `TargetTrialProtocol` (`protocol/models.py`) that mirrors Hernán's target-trial table:
  - eligibility;
  - treatment strategies;
  - assignment;
  - time zero;
  - follow-up;
  - outcomes;
  - causal contrast;
  - analysis plan.

  Every agent reads and writes it. Each run stores the protocol version and hash, the compiled SQL, the analysis and the report.

  *Why:* EmulatRx kept criteria as free strings. Typed atoms let a deterministic compiler, an auditor and a gate act on them.
- **LLMs only where language is the problem:**
  - Where an LLM is used:
    - parsing criteria;
    - proposing confounders and surrogates;
    - balance advice.
  - What an LLM never does:
    - write SQL;
    - give a concept ID;
    - compute a number;
    - route the workflow.

  *Why:* EmulatRx's own results showed local models failing mostly at concept mapping and SQL syntax, and its estimates were identical across LLMs because deterministic tools computed them. We make that a hard rule.
- **Two sides, one boundary:**
  - **The LLM side** sees the schema, the protocol and suppressed aggregate counts (below 11 is shown as "<11").
  - **The data side** runs the SQL and the statistics, and keeps patient rows.

  *Why:* HIPAA and the MIMIC DUA. Open-weight models are served locally on HPC (Ollama on Hellbender), so PHI never leaves.
- **A fixed graph with human interrupts:** LangGraph, with every node returning to a deterministic Supervisor, four `interrupt()` review points and a SQLite checkpointer.

  *Why:* the same state always gives the same route, so runs can be replayed, resumed and audited. No model can skip a review, the audit or the gate.
- **Blinding by construction:** nothing before the analysis splits outcomes by arm. The gate and attrition give patients per arm and pooled events only (S8).

  *Why:* design decisions made after seeing estimates would bias them.
- **Pre-registration and freezing:** rules are versioned (repair-v4, data-v3, rulebook-v2, compiler-v2, statistician-v2). A change is a new version and a new SCORING item, frozen by git tag.

  *Why:* rules developed on the core set must be tested on held-out trials without tuning.
- **Reproducible serving:** temperature 0, one request at a time, Ollama restarted per replicate and the model unloaded before each trial, recorded in each run's manifest.

  *Why:* replicates differed at temperature 0 until server state was controlled.

### 2.2 The Replay workflow (`graph/replay.py`)

```
draft (Trialist) -> [Repair] -> [Clinician] -> design review* -> propose concepts (Informatician)
  -> concept review* -> compile (Informatician) -> Protocol Auditor -> [fail: back to design review*]
  -> Data Support Gate -> [red: report, stop] [amber: gate review*] -> balance check (Statistician)
  -> [flagged: balance advice (Clinician) -> design review*] -> analyse (Statistician)
  -> report -> sign-off*  -> (later, blinded) Concordance agent
```

`*` marks a review interrupt. Each can be answered in one of three ways, and the report says which:
- by a person: investigator review (never called clinician review unless a clinician did it);
- by `AutoApprove`, labelled auto-approved;
- by a pre-registered rule book, labelled RULE-GUIDED REVIEW.

The Supervisor caps every loop:
- audit rounds;
- design reviews;
- concept rounds;
- balance rounds;
- LLM requests;
- steps.

A run ends in one of these statuses: `signed_off` or `returned` (a person signed off), `auto_approved`, `stopped`, `blocked`, or `excluded_s8`. Every stop records its reason (v2.1 onward).

**Three modes** (PLAN.md §4):
- Replay emulates a registered trial, and is the benchmark.
- Rehearse designs a new trial.
- Redesign tunes it, with variants as child protocol versions.

The paper evaluates Replay.

**Autonomy levels** (SCORING items 33 to 38):
- autonomous: every review by pre-registered rules (`autonomy.py`, `eval/policies/autonomous-v1.json`);
- rule book: the person answers flagged items only, with a reason per flag (`rulebook.py`);
- full human review.

### 2.3 Every agent: role, how it works, and why it was built

For each agent the Methods text gives its **role**, its **inputs and outputs**, what is **LLM vs deterministic**, **why it exists** (the problem it answers), and **how it was evaluated**.

| Agent (code) | Role | LLM vs deterministic | Why it was built | Evaluated by |
|---|---|---|---|---|
| **Supervisor** (`agents/supervisor.py`) | Routes every step from the run state and records each route with its reason; enforces loop caps and budgets; stops the run with a reason | Deterministic policy, no LLM | EmulatRx's Supervisor is an LLM, so its routing is not reproducible and could skip checks. A fixed policy makes every run replayable and auditable, and guarantees the reviews, the audit and the gate are never skipped | Route logs in every report; graph tests |
| **Trialist** (`agents/trialist.py`, `prompts.py`, `protocol/normalize.py`) | ClinicalTrials.gov record → draft protocol (EmulatRx tasks T1 and T2): criteria split into atoms (concept, value, time constraint, category), treatment components per arm, time-zero proposal | LLM, schema-constrained, one call per item. Deterministic: fetching, age/sex, outcomes and horizons, comparator by registry arm type, follow-up, value and duration normalization, and grounding checks (every text field verbatim from the record) | Protocols arrive as free text; the protocol object must be typed for everything downstream. The deterministic parts keep simple fields from depending on the model. JSON with a schema replaces EmulatRx's tags. trialist-v2 removed a benchmark trial from the few-shot example (a leak) | Phase 0: completion 80/80, identical replicates, order independence. Accuracy against gold pending. Reference agreement (κ 0.92) |
| **Repair agent** (`agents/repair.py`, repair-v4) | Fixes a draft's design before review by recorded rules: null arms (placebo, no intervention), shared components, standard-fluid comparators, timing contrasts, default grace period, values the compiler cannot take; flags what it cannot decide | Fixed rules; no LLM, no data. Uses only the trial's published contrast ("A vs B") for the arms, never an estimate | In the core run a person fixed drafts by hand (arms swapped, a placebo vehicle as a component). Autonomy needs these fixes as rules, recorded and checkable, not as hidden judgement | Developed on the core set (disclosed); tested on the held-out breadth set |
| **Clinician: confounders** (`agents/clinician.py`, `sources/` literature) | Protocol + literature → baseline confounders with cited passages | LLM, one schema call. Deterministic: PubMed searches from the protocol (cached), BM25 retrieval, and checks: each quote verbatim in its abstract; never the treatment or the outcome (fault F-h); nothing measured after time zero; age and sex always kept; every drop listed with its reason | Trialist drafts named almost no confounders (E3 recall 0%). The literature is cut off at the trial's primary completion date and excludes the trial's own papers, so the trial's result cannot leak. The verbatim check guards against invented citations | Precision, recall and F1 against the adjudicated references (item 29, disclosed): recall 48%, 61% after review |
| **Clinician: surrogates** (`agents/surrogates.py`) | For a concept the vocabulary cannot map ("plateau pressure", "SAPS II"), proposes a routinely recorded stand-in with its rationale and limitation, or says there is none | LLM for the name and rationale. Concept IDs only from the vocabulary; treatment and outcome concepts are never substituted (they would change the estimand). Accepted only with `accept_surrogates`, labelled | EmulatRx's Informatician ↔ Clinician loop; without it, unmappable concepts silently narrow the design | Concept review records; never presented as reviewed when auto-accepted |
| **Clinician: balance advice** (`agents/balance_advice.py`) | When confounders stay imbalanced or are often missing after weighting, advises keep, drop or replace for each | LLM, one call. Deterministic: which confounders are asked about; age and sex never dropped. **Result-blind**: sees SMDs, missing shares and positivity only, never an outcome, event count or estimate | EmulatRx's Statistician ↔ Clinician loop, made result-blind so the confounder set cannot be steered toward a result | Balance diagnostics; whether the loop was on is reported in each scored run |
| **Informatician: vocabulary and concept sets** (`omop/vocab.py`, `concept_sets.py`, `abbreviations.py`) | Protocol terms → candidate standard concepts (exact or synonym match, then all words, within the domain; non-standard codes mapped to standard); one proposed set per concept for review | Deterministic search; abbreviations expanded only from the protocol's own text or a reviewer-approved list | EmulatRx's local models failed most at concept mapping. Concept IDs from LLM memory can be wrong. Every candidate records how it was found, so a reviewer can judge it | Concept review; mapping κ against mimic-code |
| **Informatician: autonomous concept rules** (`agents/autonomy.py`, data-v2 and data-v3; `omop/severity.py`) | In the autonomous arm, chooses concepts from whole-database record counts and name matches. v3 adds ratio parts, composite parts and a unit check. v2 adds the standard severity covariates | Fixed rules; never by arm or outcome | A person's concept choices must become rules for autonomy. The severity set answers the bias toward harm seen in the core set (confounding by indication) | Core development (disclosed); breadth held-out |
| **Informatician: compiler** (`omop/compiler.py`, compiler-v2) | Reviewed protocol + approved concept sets → OMOP SQL: a cohort query (one boolean column per criterion, as CTEs) and the analysis frame (arms, time zero, grace period, follow-up, outcome) | Deterministic; no LLM writes SQL | EmulatRx's LLM-written SQL had semantic and structural errors (its Fig. 2b); local models did worse. Rules give the same SQL every time. They never look past time zero for eligibility, and a criterion they cannot express is reported not_compiled with its reason, never dropped | Reproduces the synthetic generator's analysis SQL; mapping κ; not-compiled rates per trial (ledger) |
| **Informatician: attrition and feasibility** (`omop/attrition.py`, `counts.py`) | The flow from persons to eligible patients, criterion by criterion; criteria not applied; patients per arm and pooled events | Deterministic; counts pass through `suppress` | Shows which criterion binds and whether the cohort is large enough, without showing outcomes by arm (S8) | Gate feasibility check; S8 exclusions |
| **Protocol Auditor** (`agents/auditor.py`) | Checks the compiled design for the errors that break emulations: A-a immortal time, A-b look-ahead, A-c time zero after treatment, A-d arms, A-e horizon, A-f new users, A-g death censored, A-h confounders after treatment, A-i grace period, A-j reviewed concept sets. A failure goes back to design review | Deterministic; reads the protocol, the compile spec and aggregate shares | LLM drafts make known TTE design errors (Hernán's list). A critic, absent in EmulatRx, catches them before any estimate. A run never reaches the gate with an unexplained failure | Fault injection: 10/10 caught, 0 false alarms; audit stops in the MIMIC runs |
| **Data Support Gate** (`omop/gate.py`) | Before any cohort: can this OMOP database support this protocol? Checks structure, CDM version, vocabulary, governance, volume, time resolution, death data, follow-up coverage, data quality, missing values, protocol concepts and feasibility. Red blocks; amber is a limitation the report states | Deterministic, aggregates only | The framework's central idea: decide whether the data can support the trial before estimating, and say why. It works on any OMOP database, which makes it portable. Item 36 made missing values amber, never red, after the first batch was blocked | Item 40, the gate's own decision; red and amber per trial (ledger) |
| **Statistician** (`agents/statistician.py`, `stats/`) | Analysis frame + plan → estimates and diagnostics: clone-censor-weight when there is a grace period, IPTW or PSM otherwise; crude Cox; balance (SMD); proportional-hazards test; KM risks; E-value; bootstrap RR, OR and RD (500). v2 adds S-MI primary (20 imputations), Crump trimming and sequential censoring weights | Deterministic fixed menu; the LLM never computes a number | EmulatRx showed that deterministic tools give identical results across LLMs. Clone-censor-weighting is needed for immortal time with grace periods. v2 answers the confounding and missingness found in the core set | Synthetic recovery against potential-outcome truth (Phase 1); Phase 2 coverage |
| **Sensitivity analyses** (`stats/sensitivity.py`, item 37) | The same pre-registered set for every analysed trial: positivity (S-P), untruncated, per-arm-truncated and overlap weights (S-W), multiple imputation (S-MI) | Deterministic; run before unblinding; outputs read only by the Concordance agent | Complete-case loss and residual imbalance on MIMIC; robustness must be shown for every trial, not chosen after seeing estimates | Validated on synthetic data; reported beside the primary |
| **Concordance agent** (`agents/concordance.py`, `eval/score_concordance.py`) | Agreement with the published RCT: standardized difference, estimate, regulatory and direction agreement; ratio of ratios; failures counted | Deterministic; no LLM. Arm orientation is confirmed by the user before any estimate is opened | Agreement must come from fixed, pre-registered metrics (RCT-DUPLICATE), never from judgement after seeing the result | Items 30 and 39 results |
| **Rule book** (`agents/rulebook.py`, rulebook-v1 and v2) | Answers every review by rule and flags what needs a person; the run pauses for flagged items only | Fixed rules; reads the protocol, the vocabulary and whole-database aggregates | Measures how much a person is still needed: autonomy with a narrow, recorded human role | 18 flagged items over 10 trials; arm comparison |
| **Reporter** (`render` in `graph/replay.py`) | Report with status, reviews and who made them, route log, repairs, Clinician sheet, audit, balance, gate, attrition, compiled cohort, estimates, limitations; banners for auto-approved, rule-guided and v2 runs | Deterministic | Every decision is traceable, and the report cannot be mistaken for clinician review | Per-trial ledger reads it |

### 2.4 Figure 1 and Algorithm 1 (what to draw)

**Fig. 1 panels:**
- **(a)** The agents with their tasks T1 to T5 (as in EmulatRx), plus the Auditor, the Gate, Repair and Concordance.
- **(b)** The LangGraph workflow of 2.2, with the Supervisor at the centre and the review interrupts marked.
- **(c)** The LLM side and the data side, and what crosses between them.
- **(d)** The three review modes: person, rule book, auto.
- **(e)** An excerpt of a generated report: status, gate table, ledger row.

**Algorithm 1:** the Supervisor's routing loop in pseudocode. For each state, it shows:
- the next allowed node;
- the caps;
- the stop conditions and their recorded reasons.

**Algorithm 2:** compiling one criterion, from atoms to concept sets to a CTE:
- the time-zero guard;
- not_compiled with its reason.

## 3. Reference papers and what to borrow (`for_paper_writing/`, git-ignored PDFs)

Four papers: EmulatRx (article and preprint), TrialPanorama, and the agentic AI adaptation survey (3.1).

**EmulatRx** (Li et al., Nat Commun 2026, plus its medRxiv preprint) is the closest work and the main comparator. **TrialPanorama** (Wang et al., npj Digit Med 2026) is a benchmark and knowledge-graph paper.

**Structure (Nature-family article):**
1. Abstract
2. Introduction:
   - the problem;
   - challenges, as "First… Second… Third…";
   - what we built;
   - a contributions paragraph.
3. Results, opening with **Overview** (the framework figure).
4. One subsection per agent or component evaluation.
5. Showcases (worked trials).
6. Efficiency (runtime).
7. Discussion:
   - what is new against prior agent systems;
   - per-component findings;
   - broader use;
   - numbered limitations;
   - future work.
8. Methods:
   - ethics;
   - data;
   - agents (a bullet list of roles and tasks T1 to Tn);
   - one subsection per component;
   - equations numbered.
9. Data availability, code availability, and the supplement (prompts, error definitions, full reports).

**Figures:**
- **Fig. 1:** a multi-panel framework figure: (a) tasks and agent roles; (b) tools; (c) agent interactions or routing; (d) capabilities; (e) an example of the generated report.
- **One evaluation figure per component group:**
  - bars of P/R/F1;
  - accuracy per error type;
  - estimated effect with its CI against the truth, per planted value.
- **Knowledge-graph or protocol-schema figure:** node types (trial, component, concept) colour-coded, with one trial worked as an example.
- **Pipeline figure** for criteria to concepts:
  - entity extraction, colour-coded as concept, temporal or value;
  - normalization to the vocabularies;
  - the stored structure.
- **Showcase panels:** the agents' workflow on one trial each.
- **Supplement:**
  - agent-interaction Sankey diagrams;
  - runtime distributions;
  - the patient-matching pipeline.

**Captions:**
- Bold "**Fig. N | Title.**", then the panels as **a**, **b**, **c**, each in one sentence.
- Then n, replicates and the error-bar meaning.
- Then the abbreviations defined at the end.

**Tables:**
- Retrieval: P/R per case query.
- Per trial: number of criteria, simple vs complex, complexity score, and errors, with a Spearman correlation.
- Synthetic recovery: method chosen, estimate (95% CI), truth.
- Questionnaire scores with a test and its p-value. The footnote names the test and whether multiplicity was adjusted.

**Metrics they use** (match them where we can, so readers can compare):
- **Concept extraction:** P/R/F1 with exact match on name, domain, temporal qualifier and value; two annotators; Cohen's κ ≥ 0.7.
- **SQL error taxonomy (Criteria2Query 3.0):**
  - semantic errors: logic error, concept missing, incorrect concept mapping;
  - structural errors: function misuse, integrity-constraint violation, schema reference, syntax;
  - accuracy is the share of trials with no error of that type.
- **Eligibility complexity:** a criterion is simple if it is one concept or one comparison; the score is the share of complex criteria.
- **Balance:** SMD < 0.1.
- **Synthetic recovery:** HR and ATE against the truth.
- **Expert Likert:** 5 points, 3 raters; Kruskal–Wallis.
- **Runtime:** median ± SD per backend.

### 3.1 The agentic AI adaptation survey (Jiang et al., arXiv:2512.16301): how to position and evaluate the framework

The survey organizes how agentic systems are improved after pretraining into four paradigms. **Agent adaptation** changes the LLM itself:
- **A1:** signalled by tool execution results.
- **A2:** signalled by the agent's final output.

**Tool adaptation** leaves the agent fixed and changes what it calls:
- **T1:** agent-agnostic tools, pre-trained or deterministic modules any agent can use.
- **T2:** agent-supervised tools, built or tuned around a fixed agent, including memory, skill libraries and subagents.

**Where Agentic-TTE sits (say this in the Introduction and Discussion):**
- **No agent adaptation:** the LLMs are frozen open-weight models, with no fine-tuning, RL or RLHF. This is a choice for reproducibility and privacy; EmulatRx uses RLHF and PPO/DPO.
- **T1 tools carry the work:** the deterministic compiler, vocabulary search, statistics library, Data Support Gate and Protocol Auditor are agent-agnostic. Their correctness is checked by verifiable execution signals: synthetic truth, fault injection, κ against mimic-code, and reproduction of the analysis SQL.
- **Adaptation happens as versioned, human-supervised rule sets:** repair-v1 to v4, data-v2 to v3, rulebook-v1 to v2, compiler-v2, statistician-v2.
  - They are developed on a development set from the agents' recorded outputs and failures, which is T2-like.
  - Each is frozen by tag and tested on a held-out set.
  - These rule books are the framework's **skills**: procedural knowledge kept outside the model, inspectable and versioned.
- **Memory:**
  - the versioned protocol object;
  - the LangGraph checkpointer state, which can be resumed and replayed;
  - the cached, date-cut literature;
  - the per-trial reports, as an audit trail.
- **The survey's main safety risk is the one we design against:** reward hacking or specification gaming. Here that would mean tuning toward the published RCT result. The guards:
  - the held-out set;
  - blinding (S8, orientations confirmed before any estimate is opened);
  - rules that may not name a trial;
  - the no-change check;
  - results that are never rescored.

**Evaluation, organized as the survey recommends** (map each result to one dimension in the Results or a summary table, like the survey's Table 8):

| Survey dimension | Our evidence |
|---|---|
| Verifiable execution metrics (tool level) | Synthetic estimator recovery; fault injection 10/10; compiler κ against mimic-code; SQL reproduction |
| Holistic utility metrics (end to end) | Decision accuracy against clinician labels (item 40); RCT agreement (R4), as a benchmark |
| Adaptation dynamics | v1 → v2 → v2.1 on the same held-out trials; development vs held-out; the no-change check |
| Generalization and robustness | Held-out breadth set; sensitivity analyses (item 37); rules not tied to one dataset |
| Cost and compute | GPU hours, LLM requests and tokens per trial, wall time, the user's flagged answers |
| Safety | No patient rows to an LLM; suppression; blinding; protections against gaming the benchmark |
| Alignment (person and agent; agent and tool) | Schema-constrained LLM outputs; verbatim grounding checks; rule-book flags answered with reasons |

**Style to borrow from the survey:**
- A formal **notation and problem-definition** subsection: define the protocol P, the database D, the gate G(P, D) ∈ {green, amber, red}, the compiled cohort C(P, D), the estimator, and the pipeline's decision δ ∈ {emulate, refuse}.
- Number the equations.
- One **taxonomy or overview figure** that places the system.
- **Comparison tables along explicit axes:** what is adapted, the signal, the cost, and the failure mode.
- A **Table of open problems.**

## 4. What is new here, to show against EmulatRx

Put each in Methods (detail in section 2) and give it its own result:
1. **Data Support Gate:** generic OMOP checks (structure, version, vocabulary, governance, volume, time resolution, death data, follow-up, quality, missing values, protocol concepts, feasibility), green, amber or red, run before any analysis.
2. **Deterministic compiler:**
   - criteria to SQL without an LLM writing SQL;
   - concept IDs only from vocabulary tables;
   - never looks past time zero;
   - every criterion it cannot express is reported, never dropped.

   *Contrast:* EmulatRx's LLM-generated SQL and its error taxonomy.
3. **Protocol Auditor:** ten design checks, A-a to A-j (immortal time, look-ahead, arms, new users, death censoring and more), validated by fault injection.
4. **Supervisor with fixed routing:** every route recorded with its reason. A route can never skip a review, the audit or the gate. Budgets are fixed.
5. **Result-blind design:**
   - S8 shows only pooled counts before the analysis;
   - the balance-advice loop never sees outcomes;
   - orientations are confirmed before an estimate is opened;
   - sensitivity analyses run before unblinding.
6. **Pre-registration and freezing:**
   - SCORING items and versions frozen by git tag;
   - a held-out test set;
   - crash-fix versions checked by a no-change test.
7. **Autonomy levels:** fully autonomous vs rule book with the user answering only flagged items, with the user's effort measured.
8. **Decision accuracy against clinician emulability labels** (item 40): sensitivity and specificity of "emulate vs refuse", and refusal reasons by a fixed rule. This is "knowing when not to emulate", which EmulatRx does not measure.
9. **Privacy:** open-weight local LLMs on HPC. LLMs see the schema, protocol and suppressed aggregates, never patient rows.
10. **Concordance agent:** R4 metrics (standardized difference, estimate, regulatory, direction agreement; ratio of ratios), failures counted.

## 5. Figures and tables to build (sources in `eval/results/`)

| Item | Content | Source |
|---|---|---|
| Fig. 1 | Framework: agents, Supervisor routing, gate, review interrupts, report | `agentic_tte/graph/`, `agents/` |
| Fig. 2 | Protocol schema / knowledge representation (trial → elements → concepts, temporal anchors to time zero), one worked trial | `protocol.json` of one Phase 0 draft |
| Fig. 3 | Compiler: a criterion → atoms → concept sets → SQL CTE, with a not_compiled example | `omop/compiler.py`, a report's Compiled cohort table |
| Fig. 4 | Component validity: synthetic recovery (estimate vs truth), fault injection 10/10, mapping κ | `phase1_recovery.md`, `fault_injection_synthetic.md`, `e2a_mimic_code.md` |
| Fig. 5 | Stage funnel per run (design → compile → audit → gate → analysed) and refusal reasons | `ledger_<run>.json` |
| Table 1 | Comparison with prior systems (EmulatRx and others): SQL by LLM or compiler, gate, audit, blinding, held-out test, local LLMs, failure accounting | papers |
| Table 2 | Per-trial ledger, core and breadth, every version | `ledger_*.md` |
| Table 3 | Decision accuracy vs the clinician labels | `emulability_*.md` |
| Table 4 | R4 agreement as a benchmark, with sensitivity analyses | `e5_agreement_*`, `breadth_mimic-v1_vs_v2.md` |
| Algorithm 1 | The Replay loop (Supervisor routing, interrupts, stop rules) as pseudocode | `graph/replay.py`, `agents/supervisor.py` |
| Algorithm 2 | Criteria compilation with time-zero guard | `omop/compiler.py` |
| Supplement | Prompts, the SCORING items, gate check definitions, audit check definitions, every trial's report | `eval/SCORING.md`, `runs/` (no patient data) |

Draw figures in the dataviz style (one palette, labelled axes, CI bars). Diagrams can go through draw.io when that connector is available.

## 6. Preprint format (Overleaf LaTeX)

The first draft is an Overleaf-ready LaTeX project in `manuscript/latex/` (`main.tex`, one file per section in `sections/`, `references.bib`, figures in `figures/`). Build locally with `latexmk -pdf main.tex`; TikZ figures render on Overleaf and show a placeholder where TikZ is missing.

**Layout: follow the adaptation survey (the user, 2026-12-14), not the Nature-family order.**

**Front matter.**
- Abstract, with a repository line.
- Figure 1: the framework.
- Figure 2: the structure of this paper, as a tree.

**Sections, in order:**
1. Introduction. Its shape:
   - the problem and three weaknesses;
   - three mechanisms (frozen agents, memory, skills);
   - two dimensions;
   - trade-offs;
   - scope and contributions;
   - study design;
   - organization.
2. Background: TTE, agentic AI for clinical research, adaptation.
3. Overview:
   - mathematical notation;
   - design principles;
   - the taxonomy table (A1/A2/T1/T2);
   - illustrative examples with a "Contrast" paragraph.
4. Agents: the agent table, then one subsection each with role, why built and Algorithm 1.
5. Tools, memory and skills:
   - compiler, with Algorithm 2;
   - auditor, gate and statistician, each with its table and equations;
   - memory;
   - rule books.
6. Comparison: axes, prior systems (check-mark table), autonomy levels, versions.
7. Evaluation:
   - the dimension table;
   - benchmark and metrics;
   - verifiable execution;
   - holistic utility;
   - every trial;
   - dynamics and reproducibility;
   - cost, safety and alignment;
   - summary.
8. Applications: Replay, Rehearse/Redesign, new OMOP databases.
9. Opportunities and limitations.
10. Conclusion.
11. Availability.

**Version names (the user, 2026-12-15).** In the paper, call the pipeline versions by what they do: Baseline (B, code v1), Confounding-adjusted (CA, v2), Baseline crash-fixed (B-fix, v1.1), Confounding-adjusted crash-fixed (CA-fix, v2.1). Map them to code names and tags once, in a footnote. Code, tags and folders keep v1/v2/v1.1/v2.1.

**Trials.** The Evaluation section has a Trial Selection subsection (`sections/trials.tex`) and a Why-each-trial subsection. Trial selection covers: why 10 then 12+10, the flow table from `replay_selection.json`, the time window, and the 22-trial table with citations.

**Style.**
- Title Case subsection titles.
- Bold caption titles.
- Each section opens with a sentence listing its subsections.

**Template.** When the user shares a template, record its limits and reference style here.

## 7. Checks before any draft is shown

- Every number traces to a committed file in `eval/results/` or `eval/SCORING.md`. Mark the source while drafting; remove the markers before submission.
- Each trial appears in the per-trial table with its stop reason.
- The text follows the house style:
  - plain short sentences, no hype words;
  - "agrees" or "does not agree", never "succeeds";
  - CIs on every rate;
  - nothing called significant with these sample sizes.
