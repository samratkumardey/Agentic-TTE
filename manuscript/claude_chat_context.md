# Agentic-TTE manuscript: context for a Claude chat

*Upload this file together with `agentic-tte-overleaf.zip` (the full LaTeX project). Written 2026-12-15, updated 2026-12-16, from the repository at commit `fded55c`. The zip is 64 pages when compiled.*

---

## 1. What you are helping with

You are helping Samrat Kumar Dey (SKD, University of Missouri) revise a research manuscript:

> **Agentic-TTE: A Data-Gated Multi-Agent Framework for Target Trial Emulation on OMOP Electronic Health Records**

- **Format:** LaTeX, compiled on Overleaf with pdfLaTeX and BibTeX (`unsrtnat`). It runs to about 16,000 words of sections plus a supplement.
- **The author:** not an expert in every field the paper touches. Prefer short, plain answers and plain wording.
- **Your role:**
  - revise wording;
  - check consistency between sections;
  - suggest structure;
  - draft missing statements when the author gives the facts.
- **Do not change any number.** Every number comes from a pre-registered, scored analysis in the code repository. If two numbers conflict, point it out; do not pick one.

## 2. What the paper is about (the framing the author chose)

**Target trial emulation (TTE)** estimates treatment effects from observational health records by mirroring a randomized trial's protocol:
- eligibility;
- treatment strategies;
- assignment;
- time zero;
- follow-up;
- outcomes;
- causal contrast;
- analysis plan.

**Agentic-TTE** is a multi-agent framework that does this automatically from a trial's registry entry, on databases in the OMOP Common Data Model. The test database is MIMIC-IV 3.1: ICU and emergency department patients at one Boston hospital, 2008–2022.

**The central principle:** LLMs are used only where the problem is language. Every step that touches data or produces a number is deterministic, inspectable and versioned.

**The contribution is the framework and why it can be trusted on other trials and data**, not how many replays agreed with their trial. The order of emphasis the author chose:
1. **How the pipeline decides each trial:** emulable, not emulable, stopped at the gate or by deterministic logic, always with a recorded reason.
2. **The reproducible multi-agent architecture.**
3. **Its use for real-world estimates,** which comes last.

**Rules for presenting results:**
- Report **every** trial's outcome and reason (the ledgers in the supplement).
- Agreement with the published RCT is a **benchmark, not truth**. It is read in context and never headlined as "k of n agreed".
- A correct refusal is a success of the gate and audit. A wrong pass or wrong refusal is a limitation, named and explained.
- Development trials (core, 12) and held-out trials (breadth, 10) are always reported apart.

## 3. Architecture (Sections 3–5)

| Part | What it is |
|---|---|
| **Trialist** (LLM) | Drafts the typed protocol from the registry entry: criterion atoms, treatment components, time-zero proposal. Arms, outcomes, follow-up, contrast and age/sex are extracted by deterministic code. |
| **Clinician** (LLM) | Proposes confounders from date-restricted, result-blind PubMed literature; proposes surrogates for unmapped concepts (concept IDs always from the vocabulary, never the model). |
| **Repair agent** | Fixed rules, no LLM, no data (repair-v4). |
| **Informatician** | Vocabulary search and the criteria-to-SQL compiler over OMOP; never looks past time zero for eligibility; reports uncompilable criteria, never drops them. |
| **Protocol Auditor** | Deterministic design checks between compile and gate (10/10 planted faults caught). |
| **Data Support Gate** | Green / amber / red on whether the data can support the trial; amber when an inclusion criterion did not compile. |
| **Statistician** | Clone-censor-weight and other estimators, bootstrap CIs, balance check, sensitivity analyses (multiple imputation, weighting, positivity). |
| **Supervisor** | Rule-based router: every node returns to it, and it records each route with its reason. |
| **Concordance agent** | Computes agreement with the published trial, only after blinding is lifted. |
| **Memory / skills** | A checkpointed protocol state (LangGraph, SQLite) and versioned rule books. |

- **Models:** open-weight, served locally on the university HPC (Ollama on Hellbender). Primary: qwen3:32b. Compared: medgemma:27b, gpt-oss:20b. No patient data ever reach an LLM.
- **Organizing idea:** the framework follows the taxonomy of agentic adaptation (Jiang et al. 2026): the models are frozen, and adaptation happens in tools and skills.
- **Is it "multi-agent"?** Yes, with a caveat the paper should state openly: only the Trialist and the Clinician call an LLM. The other agents are deterministic (code and rules), coordinated by the Supervisor through a shared, checkpointed state. Describe it as "a multi-agent framework in which LLM agents handle language and deterministic agents handle data and decisions", never as autonomous LLM agents negotiating.

**Figures that show the architecture:**
- Fig. 1 (`figures/fig1_framework.tex`, TikZ): the workflow, agents, review points and Supervisor.
- Fig. 2 (`figures/fig2_structure.tex`, TikZ): the structure of the paper.
- **Capabilities panel** (`figures/fig_capabilities.png/.pdf`, in Comparison, `fig:capabilities`): eight cards (gate, auditor, criteria to SQL, knowledge grounding, handling bias, feasibility and size, blinding and privacy, traceability), each with its evidence. The caption names what Agentic-TTE does not have (clinical notes, adverse events, subgroups, learning from human feedback), which EmulatRx covers.
- **Concept map** (`figures/fig_concept_map.png/.pdf`, in Design Principles, `fig:conceptmap`): the typed protocol P at the centre, the LLM side (blue) and the data side (grey), the Supervisor and rule books above, and the outcomes (decision, estimate, trial ledger) below.
- **Knowledge graph** (`figures/fig_knowledge_graph`, in Tools, `fig:kg`): the 10 gold-annotated trials linked to the concepts they share (criteria solid, arms dashed). **An illustration drawn from the gold annotation, not a component of the pipeline.** The pipeline uses the OMOP vocabulary graph ("Maps to", `concept_ancestor`); it does not build or reuse a graph across trials (named as future work). Never present a knowledge graph as a feature.
- **Case-study figure** (`figures/fig_case_studies`, in Case Studies, `fig:cases`): three runs as columns of agent cards, condensed by hand from each run's report and the Supervisor's routes (not summarised by an LLM, unlike EmulatRx's Figure 5), with a risk-difference strip against the trial.
- **Trial report** (`figures/fig_trial_report`, supplement, `fig:trialreport`): one-page graphical report for RSI under CA: specification, gate checks, attrition, balance check, ratio estimates, RD against the trial. Labelled auto-approved.
- **Agent hand-offs** (`figures/fig_agent_flow`, supplement, `fig:agentflow`): Sankey diagrams of the Supervisor's recorded routes in the six scored runs (923 routes, none inferred). It compares pipeline versions and review modes on one model, not LLMs.
- **Not added, by decision:** a clinical-notes figure like EmulatRx's Supplementary Figure 1. Notes are patient data, which never reach an LLM here, and the capability was never built; it is named as absent in the capabilities caption.

## 4. Names used in the paper

| Paper name | Meaning |
|---|---|
| **B** | Baseline pipeline (v1) |
| **CA** | Confounding-adjusted pipeline (v2, frozen) |
| **B-fix / CA-fix** | v1.1 / v2.1: the same with three crash fixes only (frozen) |
| **Core set** | 12 trials, development set (rules were developed on it; disclosed) |
| **Breadth / held-out set** | 10 trials, held out until the pipeline was frozen |
| **Autonomous arm** | Every review answered automatically and labelled auto-approved; failures count |
| **Rule-book arm** | Reviews answered by a pre-registered rule book; the investigator answered only flagged items |
| **S8** | The rule that nothing before the analysis splits outcomes by arm; trials below its minimum leave the set (`excluded_s8`) |
| **SCORING item N** | A numbered, dated entry in the pre-registration document (`eval/SCORING.md`) |

## 5. Key results (do not change these numbers)

### Verifiable execution (Table `tab:exec`)
- **Trialist drafting:** 80/80 drafts; replicates identical in every configuration.
- **Trialist concepts vs gold (10 trials, 123 concepts), qwen3:32b:**
  - strict F1 27% (95% CI 20–35), the **pre-registered primary**;
  - relaxed F1 55%, and 73% with lenient names (exploratory);
  - gpt-oss:20b strict 43%.
- **Trialist elements vs gold:**
  - contrast, assignment and analysis plan 10/10;
  - follow-up and primary outcome 6/10;
  - arms right but with dose or frequency wording differing, 7/10 (graded *partly correct*, never relabelled correct);
  - time zero same or acceptable 8/10;
  - eligibility 13/73 criteria strict, 24/73 relaxed (exploratory).
- **Clinician confounders:** recall 48%, precision 28%.
- **Compiler vs validated MIMIC-IV definitions:** κ 0.72–1.00. The compiler also reproduced the generator's analysis query exactly.
- **Protocol Auditor:** 10/10 planted faults caught, with no false alarm.
- **Statistician:** planted effects recovered (HR 0.5–3.0; CCW 1.03 for a true 1.00).

### Decisions (pre-registered secondary endpoints, item 40)
- **Held-out set, 8 trials meeting S8:** the clinician labelled 2 emulable and 6 not.
  - Specificity: B 6/6 (CI 54–100%), CA 5/6 (36–100%).
  - One wrong refusal and one wrong pass (BICARICU-2, CA).
- **Core set (development, reported apart):**
  - sensitivity 2/2;
  - specificity 6/9 (autonomous arm) and 5/8 (rule-book arm);
  - three wrong passes in each arm.

### Agreement with published RCTs (R4, the registered primary, read as a benchmark)
- **Core:** 1/11 (autonomous) and 1/10 (rule book), McNemar p = 1. Estimates lean toward harm (pooled ratio of ratios 3.28), which is the pattern of confounding by indication.
- **Held-out:** B 0/8, CA 2/8. After the crash fixes: B-fix 1/8, CA-fix 2/8 (secondary).

### Human and AI-assisted ratings added on 2026-12-15 (exact labels matter)

**Gold annotation**
- Two annotators (κ 0.43 on concept presence and domain).
- An LLM first pass adjudicated their disagreements, and the investigator checked every row.
- **Never call it clinician-adjudicated.**

**Time-zero ratings**
- Two people rated the drafted time zeros: 17/39 agreement, weighted κ 0.20.
- All 22 disagreements were settled by one rule the investigator chose: an eligibility event that starts both arms at the same moment counts as an acceptable alternative.

**Second emulability rater**
- A second clinician rated the 22 trials independently.
- Agreement: 75/88 labels (κ 0.53), 13/22 trial verdicts (κ 0.27). Every disagreement was "not emulable" (rater 1) vs "emulable" (rater 2).
- Scores still use the first clinician's labels, which were frozen before the held-out run.
- The name and role are still pending.

**Audit of the core decisions**
- Two clinicians (H.R., A.Q.) rated 486 decisions **with the help of an AI tool**: a random 20% of core trials in both arms, plus 10 rule-flagged reviews.
- The lower of the two ratings was used per row, a rule fixed beforehand.
- Combined result: 52% appropriate, 36% questionable, 13% wrong, with κ 0.14 (poor agreement).
- **Always describe it as AI-assisted.** The returned workbooks first named the AI tools as raters.

**Cost:** qwen3:32b drafted 10 trials in 22 minutes of GPU time with 101 LLM calls.

### Why qwen3:32b, and why eligibility scores low (both now explained in the paper)
- **Model choice** (Benchmark subsection, "Models"): qwen3:32b was fixed as the MIMIC-IV model in the pre-registration, before the gold existed and before any estimate, on completion and run time. It drafted 20/20 pilot protocols while gpt-oss:20b timed out on 9, and took 22 minutes against 92 in the final run. The gold later showed gpt-oss:20b extracts details better (strict F1 43% vs 27%). The model was not switched after seeing scores, because that would bias the comparison and the frozen results cannot be rerun. The Trialist is a configuration setting.
- **Eligibility** (Evaluation notes, "Why eligibility scores low"): a trial counts as correct only if at least 90% of its criteria are fully right, and a criterion is fully right only if every concept matches on name, domain, value and time. The bar was fixed before scoring. It is strict because the compiler runs exactly what is written. Some misses do not change the cohort: an added "at time zero" compiles to the same query as no time. Wrong or missing values do change it. Never loosen the primary definition; a new measure could only be exploratory and labelled as added after the results.

### The three case studies (Overview, `sec:examples`, Figure `fig:cases`)
All held-out, automatic runs (no person reviewed them); every number is from the run's `report.md`.
- **Case 1, RSI under CA: reaches the endpoint and agrees.** Ketamine vs etomidate. 4 of 15 criteria compiled; audit passed; gate amber (319 vs 150 patients, 105 pooled deaths); the balance loop sent the design back once. Statistician: IPTW (active comparator), multiple imputation, Crump trimming (362 of 469 analysed), largest weighted SMD 0.08; HR 0.95 (0.57–1.57), RR 0.92, OR 0.89, RD −2.2 points (−11.8 to 7.5) vs trial −0.8 (−4.5 to 2.9); E-value 1.24. Agrees on all four measures and under multiple imputation. Noted openly: PH test p = 0.03 (the HR is an average; agreement is scored on the RD); the pre-analysis balance check used complete cases (40 of 469); 200 bootstrap resamples per imputation (item 39's setting, disclosed). Under B the same trial gave no risk measure (a failure).
- **Case 2, BICARICU-2 under B-fix: a correct refusal.** The Auditor failed A-c (6% had bicarbonate in the 7 days before time zero); the run stopped with no estimate. **Caveat found in the logs:** the name rule mapped "pH" to a phosphate measurement, and time zero waited for that criterion, which likely contributed to the failure. The refusal is correct but partly rests on a concept error.
- **Case 3, BICARICU-2 under CA: a wrong pass.** pH unmapped, so 5 criteria compiled (pH, PaCO2, AKI stage, SOFA not applied). Clone-censor-weight (1-day grace), multiple imputation, trimming (548 of 1,024); residual imbalance flagged (SMD 0.104). HR 1.91 (1.10–3.31); RD +23.6 (−3.0 to 50.1) vs trial 0.4 (−7.2 to 8.0): agrees only through the wide interval; 3 of 4 sensitivity analyses lose it. Likely confounding by indication, since the severity criteria did not compile.

**Why no PSM or doubly robust estimator** (paragraph before the cases): a fixed, frozen menu picks the method from the design: IPTW (stabilised weights) for an active comparator, clone-censor-weight for initiation vs none. PSM is in the menu but used only if the protocol asks (none did; it estimates the ATT and drops unmatched patients). A doubly robust estimator was planned but never built and validated before the freeze. Overlap weights (ATO) and truncated weights ran as pre-registered sensitivity analyses. Choosing a method after seeing agreement would be tuning on the answer. Never report PSM, doubly robust, RSF or other values for these trials: they were not run.

### The three trial sets (a common source of confusion)
| Set | Trials | Used for |
|---|---|---|
| Phase 0 (EmulatRx's 10 MIMIC trials) | 10 | Drafting only: the Trialist against the gold annotation, three models |
| Core | 12 | Development: rules built here; both review modes (autonomous and rule-book) |
| Held-out (breadth) | 10 | The test, after freezing: B, CA, B-fix, CA-fix |

Only Lyu et al. (NCT03872011) is in both Phase 0 and the 22 MIMIC trials.

### How "success from data to estimate" is measured
1. **Ran end to end** (the "Analysed" row of `tab:funnel`): core 5/12 in each arm; held-out 1, 2, 2 and 3 of 10 for B, CA, B-fix, CA-fix; synthetic 3/3, every interval covering the planted truth.
2. **The right decision:** compared with the clinician labels (correct pass, correct refusal, wrong pass, wrong refusal).
3. **A believable estimate:** truth on synthetic data; four sensitivity analyses and the RCT benchmark on MIMIC-IV.

Reaching an estimate is not success by itself: a trial the data cannot support should stop.

### Novelty (how to state it)
The building blocks are not new (OMOP, clone-censor-weight, LangGraph, LLM extraction). What is new is the combination and its evaluation:
- a feasibility decision before any estimate, scored against clinician labels;
- no LLM writes SQL, gives a concept ID or routes the workflow;
- blinding by construction;
- a pre-registered, frozen, held-out evaluation that reports every trial.

The comparison covers only EmulatRx and Criteria2Query 3.0. Before claiming "not available in the literature", a search of 2025–2026 work on LLM-based trial emulation is still needed.

## 6. Writing rules for this paper

- **Review labels:** never call auto-approved or rule-decided reviews "clinician review". Say "auto-approved", "rule-guided", or "investigator review" (the author's own decisions).
- **Gold and audit labels:** never call the gold "clinician-adjudicated". Never call the audit a clinician audit without "AI-assisted".
- **Agreement claims:** never claim RCT agreement for a trial without a published numeric result.
- **Primary vs secondary:** keep the strict concept F1 as the primary Trialist measure; relaxed and lenient are exploratory and labelled so. R4 agreement is the registered primary: report it as registered, briefly, and don't call it secondary. Decision accuracy is the pre-registered secondary.
- **Development vs held-out:** always keep them apart.
- **Style:**
  - plain words and short sentences;
  - bullets for lists of results;
  - every figure and table referenced in the text;
  - numbers with their denominators and CIs.
- **Red markers:** `\pending{...}` prints a red "[PENDING: ...]" marker. Don't remove one unless the author gives the missing fact.

**Point to check:** the abstract says agreement with published trials was "kept as a secondary benchmark", while the registered design calls it the primary endpoint (read as a benchmark). Suggest wording that keeps both facts. Don't silently change it.

## 7. What is still pending (all need the author)

1. **Authors:** co-authors, department and full affiliations (`main.tex`, `\pending{co-authors}`).
2. **Second emulability clinician:** name or initials, role, and whether they had seen any pipeline result (`sections/evaluation.tex`, Clinician labels paragraph).
3. **Public repository and archive DOI** (`sections/abstract.tex`, `sections/availability.tex`).
4. **Ethics:** IRB determination for de-identified MIMIC-IV, and the data classification confirmed with the research computing service (`sections/availability.tex`).
5. **CRediT author contributions** and the **competing-interests** statement (`sections/availability.tex`).
6. **Can stay as written:** "data classification confirmed before any EHR data are used" (`sections/applications.tex`); "Second database: planned" (`sections/comparison.tex`), which is the future CREST-2 work on an Oracle Health EHR.
7. **A figure** still to export from draw.io (`sections/tools.tex`, `fig_compile_example`). The PNG exists; the author decides on figures.

## 8. Project files (in the zip)

```
main.tex               preamble, title, author, section order
references.bib         37 references
sections/
  abstract.tex         abstract and code link
  introduction.tex
  background.tex       TTE; agentic AI for clinical research; adaptation of agentic systems
  overview.tex         notation, how each target-trial element is emulated, design principles,
                       place in the adaptation taxonomy, three case studies (sec:examples)
  agents.tex           Supervisor, Trialist, Clinician, Repair, Concordance
  tools.tex            Informatician (vocabulary, compiler), Protocol Auditor, Data Support Gate,
                       Statistician, memory, rule books and review modes
  comparison.tex       comparison with prior systems (e.g. EmulatRx), autonomy levels, versions
  evaluation.tex       benchmark (includes trials.tex), verifiable execution, holistic utility,
                       every trial, why each failed or reached an estimate, dynamics and
                       reproducibility, cost/safety/alignment, summary
  trials.tex           trial selection (input inside evaluation)
  applications.tex     Replay, Rehearse and Redesign, new OMOP databases
  opportunities.tex    expressiveness, design-level gating, extraction errors, co-adaptation,
                       continual and safe adaptation, efficiency, limitations
  conclusion.tex
  availability.tex     data, code, ethics, contributions, competing interests
  supplement.tex       full per-trial ledgers; supplementary figures (agent hand-offs,
                       RSI trial report)
figures/               PNG/PDF figures from the analysis scripts; fig1/fig2 are TikZ (.tex);
                       .drawio sources
tables/                generated rows (ledgers, designs, run cost) read with \inputrows
```

**Compiling on Overleaf:** upload the zip as a new project. Set the compiler to pdfLaTeX and the main document to `main.tex`. TikZ figures fall back gracefully if TikZ is missing.
