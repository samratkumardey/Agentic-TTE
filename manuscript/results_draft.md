# Results (draft 2, 2026-12-15)

The paper's question is whether a multi-agent pipeline with a Data Support Gate can be trusted to emulate a target trial, and to refuse one, on data it was not built for. The results are therefore organized by the evidence for trust: each component against known truth; the pipeline's decisions; every trial's path; reproducibility; and autonomy. Agreement with published RCTs comes last, as a benchmark read in context, not as the measure of success.

Notes for drafting (removed before submission):
- Every number comes from a committed file, named in brackets.
- **[PENDING]** marks results that are not final.
- **[LEDGER]** marks a cell filled from `eval/trial_ledger.py` run on Hellbender.
- The style rules are in `.claude/skills/tte-manuscript/SKILL.md`.

## 3.1 Overview

The framework has these parts (Fig. 1):
- **Five agents, routed by a Supervisor:** the Trialist, the Clinician, the Informatician (the concept mapper and criteria compiler), the Statistician and the Concordance agent.
- **Two automatic checks:** the Protocol Auditor and the Data Support Gate.
- **Four review points:** design, concepts, gate and sign-off. Each can be answered by a person, by a pre-registered rule book, or automatically.

Every route the Supervisor takes is recorded with its reason. No route can skip a review, the audit or the gate.

The framework was evaluated at three levels:
1. **Components on synthetic OMOP data** with known truth.
2. **The whole pipeline on MIMIC-IV 3.1** (OMOP CDM 5.4), in 22 ICU trials. 12 core trials were used for development and 10 breadth trials were held out until the pipeline was frozen. Each set was fixed by a pre-registered selection rule before any estimate was seen.
3. **Its decisions against a clinician's per-trial labels** of what MIMIC-IV can emulate, made before the held-out run.

Each scored run was pre-registered (`eval/SCORING.md`), run with frozen code identified by a git tag, and blinded: no estimate was opened before the run finished and the arm orientations were confirmed.

## 3.2 Each component does its job

**Protocol drafting (Trialist).** Four open-weight model configurations drafted protocols for 10 trials in two replicates. All 80 drafts were produced, with no failure, and each replicate was identical to its pair [phase0_exit-H100-final.md]. This held only with fixed serving conditions: one request at a time and a server restart per replicate. Without them, replicates differed at temperature 0 [SCORING amendments 7–10].
- **Reference protocols:** two independent annotators agreed on clinical vs administrative criteria (183/188, κ 0.92). They agreed in 12/12 trials on the arms, comparator, contrast, estimand and outcome horizon, but in only 5/12 on the grace period [e3_reference_agreement.md]. So the grace period is a hard element even for people.
- **[PENDING]** Concept extraction P/R/F1 against the gold annotation, in EmulatRx's exact-match definition, so the two can be compared.

**Confounders (Clinician).** Drafts from registry text named almost none (recall 0%) [e3_qwen3_32b.md]. The Clinician agent proposes confounders from literature cut off at each trial's primary completion date. It reached recall 48% (61% after a rated match review), precision 28%, with identical replicates in 12/12 trials [e3_clinician_qwen3_32b_v4.md]. It was developed after the references were seen (disclosed, SCORING item 29).

**Concept mapping and compilation (Informatician).** Criteria are compiled to SQL by deterministic rules, not written by an LLM. Concept IDs come only from the vocabulary tables, no criterion may look past time zero, and a criterion that cannot be expressed is reported as not compiled, never dropped.

Against the validated mimic-code definitions in about 65,000 ICU patients [e2a_mimic_code.md]:

| Definition | κ |
|---|---|
| Creatinine | 1.00 (exact) |
| Age 65 and over | 0.98 |
| Norepinephrine within 24 h | 0.95 |
| Lactate | 0.82 |
| Invasive ventilation within 24 h | 0.72 |

Each disagreement went in the direction predicted before the run from the two definitions' differences.
- **[LEDGER]** Per-trial criteria compiled, not compiled and not emulable (Table 2), with EmulatRx's complexity score, so compile failures can be related to criterion complexity.

**Design checks (Protocol Auditor).** On synthetic data with a correct design, the Auditor raised no false alarm and caught 10 of 10 planted design faults, each by its target check [fault_injection_synthetic.md]:
- immortal time;
- look-ahead in eligibility;
- time zero after treatment start;
- swapped arms;
- outcome horizon;
- prevalent users;
- death censored;
- the treatment used as a confounder;
- a missing grace period;
- a wrong concept set.

Uncaught, the worst of them moved the log hazard ratio 0.17 from the truth, against 0.04 for the correct design.

**Estimation (Statistician).** On synthetic cohorts (n = 6,000 per scenario), weighting recovered the true marginal hazard ratio for planted effects from 0.5 to 3.0 [phase1_recovery.md].
- **Grace period:** with treatment started within a grace period, clone-censor-weighting recovered the truth (1.03 for a true 1.00). Unweighted cloning gave 1.48.
- **End to end:** three trials replayed from real drafts on synthetic OMOP all covered the planted effect [phase2_replay.md].

## 3.3 The pipeline knows when it cannot emulate

Before the held-out run, a clinician labelled each trial's treatment, comparator, outcome, and population with its time zero as emulable in MIMIC-IV or not. Of the 8 held-out trials that met the sample-size floor, 2 were emulable and 6 were not [SCORING item 40; breadth_mimic-v1_vs_v2.md].

| | v1 | v2 |
|---|---|---|
| Specificity: refused when not emulable | 6/6 (exact 95% CI 54–100%) | 5/6 (36–100%) |
| Sensitivity: emulated when emulable | 1/2 | 1/2 |
| Refusals with a reason the fixed rule could classify | 6/7 | 5/6 |

The main finding is that **the pipeline refuses what the data cannot support**, and it does so in the later checks, not in the gate alone.
- **The gate alone** passed most non-emulable trials that reached it.
- **The refusals** came from:
  - criteria or outcomes the compiler could not express (the commonest reason);
  - design-audit failures;
  - a red gate where the data lack the population.
- **The errors were one of each kind, and both are explained:**
  - one wrong refusal, an emulable trial stopped by the arm check;
  - one wrong pass in v2, a non-emulable trial that reached an estimate only through a wide interval.
- **Software crashes:** two of v1's correct refusals were crashes, right by accident. They are counted, then fixed (3.5).

**[PENDING]** The same decision scores on the 12 core trials, which also carry clinician labels; development results, reported apart.

## 3.4 Every trial, step by step

Tables 2 and 3 give every trial's path: how far it got, what the audit and the gate decided, and why it stopped.

**Table 2. Core trials (development set), both arms** [e5_agreement_mimic-autonomous-2.md, e5_agreement_mimic-secondary.md, PLAN.md §17]

| Trial | Autonomous arm | Rule-book arm | Why |
|---|---|---|---|
| ACURASYS | estimate | stopped at concept review | No PaO2/FiO2 concept, and it cannot be computed; PaO2 or FiO2 alone is a different event (user, rule RB-C3) |
| CRISTAL | no analysis frame | estimate | Autonomous: [LEDGER]. Rule book: colloids chosen as albumin, hetastarch, dextran (user's flagged answer) |
| APROCCHSS | below S8 | below S8 | 27 treated patients at the first gate |
| CHEST | blocked | blocked | No eligible patients: tetrastarch is not used in MIMIC-IV |
| ADRENAL | estimate | estimate | – |
| HYDRAREA | no analysis frame | no analysis frame | Non-death outcome with no concept in the data |
| BICAR-ICU | no analysis frame | no analysis frame | Composite outcome the compiler cannot express |
| CAPE COD | estimate | estimate | – |
| STARRT-AKI | estimate | estimate | – |
| EvK | estimate | estimate | – |
| ECLS-SHOCK | no analysis frame | below S8 | Autonomous: [LEDGER] |
| LOVIT | no analysis frame | no analysis frame | Composite outcome the compiler cannot express |

**Table 3. Held-out breadth trials, all four versions** [breadth_mimic-v1_vs_v2.md, SCORING item 41]

| Trial | Clinician label | v1 | v2 | v1.1 | v2.1 | Why |
|---|---|---|---|---|---|---|
| SUP-ICU | not emulable | crash | crash | estimate | estimate | Crash: a confounder listed twice (fixed in .1) |
| RSI | emulable | estimate (no risk difference) | estimate | as v1 | as v2 | v1 produced no risk measure |
| SOAP II | emulable | stopped | stopped | stopped | stopped | Audit A-d, the arm check (a wrong refusal) |
| VIOLET | not emulable | no analysis frame | no analysis frame | same | same | Passed the gate; frame not expressible |
| ROSE | – | below S8 | below S8 | same | same | Reported apart |
| BICARICU-2 | not emulable | crash | estimate | stopped | estimate | v1: range with one bound missing; v1.1: audit A-c |
| NCT03872011 | not emulable | stopped | stopped | stopped | stopped | Audit A-j, reviewed concept sets |
| CATS | – | below S8 | below S8 | same | same | Reported apart |
| DESIRE | not emulable | stopped | stopped | stopped | stopped | Audit A-d |
| Tongyoo | not emulable | blocked | blocked | same | same | Red gate |

The stop reasons for v1 and v2 were read from their reports. The v1.1 and v2.1 runs record them directly.

**Stage funnel.** **[LEDGER]** The count of trials reaching each stage (design → compile → audit → gate → analysis) per run, as Fig. 5. The pattern the tables already show:
- the agents drafted every trial;
- the trials that stopped did so at three points:
  - **the gate:** mostly the sample-size floor (S8), with a few red checks where the data lack the population or the treatment;
  - **expression:** outcomes and criteria the compiler cannot represent;
  - **the design audit.**

**[LEDGER]** Reviews per trial (auto, rule or person), Supervisor steps and LLM requests.

## 3.5 Reproducibility and traceability

- **Identical replicates:** the drafts and the Clinician's sheets were identical across replicates in every trial (3.2).
- **Order independence:** forward and reverse order gave identical drafts per trial [SCORING.md, 2026-10-25 entry].
- **Frozen versions:** every scored version was frozen by git tag before its run, and the run script refused to start otherwise.
  - The held-out set was not run by any version before v2 was frozen.
  - Three software faults found in the held-out run were fixed in v1.1 and v2.1, with no rule changed: a confounder listed twice, a range with one bound missing, and the stop reason not recorded.
- **No-change check:** across all 10 held-out trials, every trial that had finished under v1 or v2 gave the same status and the same analysis under v1.1 or v2.1. The only exception is the stop reason, which is now recorded [SCORING item 41]. The fixed versions therefore change only the crashed trials, and every stopped run now states why it stopped.
- **Original results kept:** the scored results of v1 and v2 stand as they were. The fixed versions are reported beside them.

## 3.6 Autonomy and human effort

The same frozen pipeline ran the 12 core trials in two arms:
- **Autonomous:** every review decided by rule.
- **Rule book:** the user answered only the items the rules flagged.

The rule book flagged 18 items over 10 trials, 1 to 4 per trial [arms_mimic-autonomous-2_vs_mimic-secondary.md]. The flagged answers changed which trials reached an estimate: one more reached it, and one stopped for a reason the user gave. They did not change any analysed cohort, so the two arms' estimates were identical wherever both had one. The two arms did not differ in agreement (McNemar p = 1, no discordant pair).

Most of the pipeline's decisions can therefore be made by explicit rules, and the person's role narrows to a few flagged judgments, each with a recorded reason.

## 3.7 Benchmark against the published trials (secondary)

Agreement with an RCT is read as a benchmark, not as truth: MIMIC-IV patients and practice differ from trial populations. Failures count as disagreement.

**Core trials (development):**
- Standardized-difference agreement was 1/11 (autonomous) and 1/10 (rule book).
- Where an estimate existed, it leaned toward harm (pooled ratio of ratios 3.28, 95% CI 2.45–4.39, autonomous) [e5_agreement_*].
- This is the pattern of confounding by indication: sicker patients receive these ICU treatments, and the first version's confounders did not capture severity. Version 2 added a standard severity set, multiple imputation for missing covariates, overlap trimming and sequential weights [SCORING item 39].

**Held-out trials:** standardized-difference agreement was 0/8 for v1 and 2/8 for v2 (McNemar p = 0.5) [breadth_mimic-v1_vs_v2.md]. The two v2 agreements differ in kind:
- **One trial** agrees on every measure and under multiple imputation.
- **The other** agrees only through a wide interval. It was labelled not emulable, and three of four pre-registered sensitivity analyses lose the agreement.

**Reading these together with 3.3:** the agreement count mostly reflects which trials the data can support. Among the trials labelled emulable, v2 agreed in 1 of the 1 it analysed. Its other agreement came from a trial it should have refused.

**[PENDING]** SUP-ICU under v1.1 and v2.1, after its sensitivity analyses; reported as "after the crash fixes".

## 3.8 Efficiency

- **Drafting:** about 0.4 GPU hours for 10 trials on one H100 [phase0_exit-H100-final.md].
- **An autonomous run:** **[PENDING]** median and range per trial, from the run manifests.
- **v2's primary analysis** (multiple imputation with bootstrap, about 4,000 weighted refits) scales with cohort size. For the largest held-out cohort it ran for more than 3 hours on about 19 CPU cores [SCORING item 41].
- **The user's effort:** 18 flagged answers over 10 trials (3.6).

## 3.9 What this supports for other trials and data

- **No dataset-specific rules:** the gate's checks, the compiler's rules and the audit checks are written against the OMOP CDM and the protocol. None names a trial, a drug or MIMIC-IV.
- **Known failures, known reasons:** when the pipeline fails, it stops with a stated reason, mostly an element the data or the compiler cannot express. It does not produce a quiet estimate.
- **The open error:** a trial whose data look adequate but whose design is not emulable can still pass. That is the case for clinician review at the gate.

These points are what carries to a new database, such as an Oracle Health EHR in OMOP, more than any agreement count on MIMIC-IV.

## Open items

1. **[LEDGER]** Run `eval/trial_ledger.py` on Hellbender for the 6 MIMIC runs. Fill Tables 2 and 3, the funnel (Fig. 5) and the review counts.
2. **[PENDING]** Gold annotation: concept P/R/F1 in EmulatRx's definition.
3. **[PENDING]** Item 40 decision scores on the core set (development).
4. **[PENDING]** SUP-ICU scores under v1.1 and v2.1, and its wall time.
5. **[PENDING]** Clinician audit status (items 29 and 33).
6. Algorithms 1 and 2 (Replay loop, compiler) and Table 1 (comparison with EmulatRx and others) belong to Methods and Introduction; see the skill's figure plan.
