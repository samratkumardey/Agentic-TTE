# Agentic-TTE: notes for Claude Code

Read [PLAN.md](PLAN.md) for the architecture and roadmap, and [hpc/HELLBENDER.md](hpc/HELLBENDER.md) before changing anything that runs on the cluster.

## Where things run

- **This PC** is where code is written, tested (`uv run pytest`), committed and pushed.
- **Hellbender** (MU HPC) is where models run on GPUs. It only ever `git pull`s. The checkout is at `~/data/Agentic-TTE`.
- The user runs Hellbender commands themselves and pastes the output back. Give commands they can copy as they are, run from `~/data/Agentic-TTE` after `source hpc/env.sh`.

## Rules for cluster changes

1. `hpc/HELLBENDER.md` is the source of truth for paths, quotas, partitions, GRES names and pitfalls. Do not change a path, port, partition or resource request without checking it, and update that file in the same commit when a cluster fact changes.
2. `hpc/env.example.sh` must always hold working Hellbender values. `hpc/env.sh` is the user's git-ignored copy; when the example changes, tell the user which lines to copy over.
3. Every `apptainer exec ... ollama` call passes `OLLAMA_*` settings with `--env` (the image overrides `OLLAMA_HOST` otherwise).
4. Never default to port 11434 on Hellbender; a personal Ollama uses it.
5. GRES names are case-sensitive (`gpu:H100:1`, `gpu:A100:1`). Never request MIG slices.
6. Large files go under `~/data` or `/cluster/pixstor/data/$USER/tte-project`, never `$HOME` (50 GB). `~/data` is nearly full: say how much space a new step needs before it runs.
7. Every GPU run writes `manifest.txt` (job, node, GPU, git commit, Ollama version, model). Keep this for new run scripts too.
8. After changing anything under `hpc/`, run `bash -n` on the scripts and list the exact Hellbender commands the user should run next.

## Data rules

- No patient-level data in git (MIMIC-IV DUA, HIPAA). The pre-commit hook enforces this; do not bypass it.
- Before any phase brings MIMIC-IV or EHR data to Hellbender, remind the user to confirm the data classification level with RCSS.
- **MIMIC-IV 3.1 is already on Hellbender.** On 2026-10-26 the user confirmed that the data use agreement covers it and that RCSS has no issue with it (locations: hpc/HELLBENDER.md). No need to ask again for MIMIC-IV. Oracle or other EHR data still needs its own confirmation.
- MIMIC-IV, its Postgres build, the OMOP CDM and the vocabulary move to the user's mode-700 folder in the lab storage (`$ATTE_LAB_DIR`). The user confirmed the lab's PhysioNet licence on 2026-10-26. Keep that folder private, and never widen its permissions on the user's behalf.

## Current state (2026-10-24)

The Phase 0 exit criterion is met. The exit run (commit 586e128, H100, interactive) is in `runs/exit-H100/` on the PC (not in git); results are in `eval/results/phase0_exit-H100.md`.
- qwen3:32b and medgemma:27b: 20/20 protocols each.
- gpt-oss:20b: 11/20; the rest timed out.
- Replicates differ at temperature 0.

The gold annotation exists (`eval/gold/<NCT>.gold.json`, SCORING item 42: two annotators, LLM first-pass adjudication, investigator check; never call it clinician-adjudicated). Part B is scored (`eval/score_gold.py`, item 43, `eval/results/partB_exit-H100-final.md`); part C is not yet. Never report an accuracy number that is not computed against this gold.

Reproducibility (eval/SCORING.md amendments 7-10, hpc/HELLBENDER.md):
- Replicates are identical once Ollama restarts per replicate. The exit run's disagreement came from server state.
- Every scored run uses OLLAMA_NUM_PARALLEL=1, restarts Ollama per replicate and unloads the model before each trial (the script defaults). Never score a run without these settings in its manifest.
- The 586e128 exit run is the pilot, not scored for accuracy.

Order independence was confirmed on 2026-10-25 (forward vs reverse, 6/6 identical). Hellbender writes outputs only under `runs/` (HELLBENDER.md sync rule 4).

**Final benchmark run done** (2026-10-25, commit 9e09bdf, `gpu` partition, H100 NVL; `runs/exit-H100-final/` on the PC, not in git; `eval/results/phase0_exit-H100-final.md`). Arms: qwen3:32b, medgemma:27b, gpt-oss:20b default, gpt-oss:20b `low`.
- 80/80 protocols, with 0 failures.
- Replicates identical in every arm.

This is the run that accuracy (parts B and C) will be scored on, once the gold annotation exists. No further GPU runs are needed for Phase 0.

Phase 2 (PLAN.md §15) has four parts built:
- the Data Support Gate (`agentic_tte/omop/gate.py`);
- OMOP concept mapping with clinician review (`agentic_tte/omop/vocab.py`, `concept_sets.py`);
- the criteria-to-SQL compiler (`agentic_tte/omop/compiler.py`);
- attrition and feasibility (`agentic_tte/omop/attrition.py`), the gate's last check.

Rules for that code:
- Concept IDs come only from vocabulary tables, and only reviewer-approved sets are used.
- The compiler never looks past time zero for eligibility.
- Criteria it cannot compile are reported, never dropped silently.
- Its frame must keep reproducing `synth.omop.ANALYSIS_SQL`.
- Counts that leave the data side go through `suppress` (`AttritionReport.public()`).

The end-to-end Replay is a LangGraph graph (`agentic_tte/graph/replay.py`). Its clinician reviews (design, concepts, amber gate, sign-off) are `interrupt()`s with a SQLite checkpointer.
- The Protocol Auditor (`agents/auditor.py`) runs between compile and the gate. A failure goes back to design review, where the reviewer fixes the design or overrides it with a reason.
- Never let a run reach the gate with an unexplained audit failure.
- The gate turns amber when an inclusion criterion did not compile (SCORING.md item 32). Review answers are written with `replay design-answer` and `concepts decide`, from the user's own decisions; never choose an arm, criterion, concept or time zero for them. A trial may be restarted only before its first gate, and the old run is kept with its reason.
- The study design is SCORING.md item 33 (2026-11-23): the primary arm is fully autonomous (auto-approved, labelled, failures count); the secondary arm answers reviews from a pre-registered rule book, the user handling only flagged items; a clinician audits a sample. In the autonomous arm the agents' rules choose arms, criteria and concepts; outside it, the rule above holds.
- The Repair agent (`agents/repair.py`, `replay start --repair`) is fixed rules, no LLM, no data; the contrast it uses is the published "A vs B", never an estimate. Its rules (now repair-v4, SCORING.md items 34 and 35) were developed on the 12 core drafts (disclosed); the breadth set is held out. Never change a rule without a new rules version and a new SCORING item, and never tune it on a breadth-set trial.
- The autonomous arm (SCORING.md item 34, confirmed by the user on 2026-11-24; item 35, repair-v4, confirmed by the user on 2026-11-24; item 36, the gate's missing-value check and one rerun, confirmed by the user on 2026-11-26) runs through `hpc/replay_autonomous.sh`, which refuses to start until items 34 to 36 are confirmed, with `--repair --autonomy --balance-advice` and `--auto eval/policies/autonomous-v1.json`: time zero by rule (`tz-v1`), concepts chosen from whole-database record counts and name matches (`data-v2`, never by arm or outcome), surrogates not accepted, a failed audit stops the run. The same rule-freezing applies to these rules. The first batch (2026-11-26, `runs/mimic-autonomous/`) was blocked at the gate in all 12 trials by the missing-value check; it is kept and reported, and the second run (`mimic-autonomous-2`) is the only rerun. Its five analysed trials' primary results stand; SCORING item 37 (confirmed by the user on 2026-12-04) adds pre-registered sensitivity analyses (multiple imputation, weighting, positivity) applied to every analysed trial, validated on synthetic data first. Write the manuscript about the framework and why it can be trusted on other trials and data (the user, 2026-12-15): report every trial's outcome and reason (`eval/trial_ledger.py`), treat RCT agreement as a secondary benchmark, and follow `.claude/skills/tte-manuscript`. Arm orientations for `mimic-autonomous-2` were confirmed by the user on 2026-12-03 (`eval/reference/orientations_mimic-autonomous-2.json`). The secondary arm's rule book is SCORING item 38 (`rulebook-v1`, confirmed by the user on 2026-12-03): no estimate of either arm is opened until every secondary-arm run has finished.
- The secondary arm runs through `hpc/replay_secondary.sh` (`replay start --autonomy --rulebook`, no `--auto`; `agents/rulebook.py`; `runs/mimic-secondary/`). A flagged stage pauses; the user answers only the flagged items, with a reason per flag in `rulebook.json`. The arm finished on 2026-12-04 (5 analysed, 5 failures, 2 excluded_s8; PLAN.md §17); its orientations were confirmed by the user on 2026-12-04 (`eval/reference/orientations_mimic-secondary.json`). Item 37 (confirmed 2026-12-04) is built (`stats/sensitivity.py`, `statistician.sensitivity`, `replay sensitivity`) and validated on synthetic data (`tests/test_sensitivity.py`); it runs on both arms through `hpc/sensitivity_submit.sh` (CPU) before either arm's estimates are opened. Its outputs print no estimate; `sensitivity.json` is read only by the Concordance agent at unblinding. **Both arms were scored on 2026-12-13** (`eval/results/e5_agreement_mimic-*`, `arms_mimic-autonomous-2_vs_mimic-secondary.*`; PLAN.md §17): 1/11 and 1/10 agree, McNemar p = 1, estimates biased toward harm. These are final for the core set; never rescore with changed rules, and recompute the sets for S8 exclusions only by SCORING item 9. On Hellbender, scoring writes with `--out runs/results`. **SCORING item 39 (confirmed by the user on 2026-12-13):** pipeline v2 (compiler-v2, data-v3, rulebook-v2, statistician-v2), developed on the core set and tested on the 10 held-out breadth trials against v1. Rules stay general: never name a trial, drug or published estimate, and never tune toward a trial's RCT result. Follow its order (code and test v2 on synthetic data, develop on the core with each change logged in item 39, freeze, then the breadth set); no breadth trial is run by any version before v2 is frozen. **v2 was frozen on 2026-12-13 at commit `fd91e4a` (tag `pipeline-v2-frozen`, the user's decision):** never change v2's code or rules; a change is a new version and a new SCORING item. **SCORING item 41 (confirmed 2026-12-14): v1.1 and v2.1** are v1 and v2 with three crash fixes only (a confounder listed twice, a range with a missing bound, the stop reason recorded), **frozen at `40904ba` (tag `pipeline-v2.1-frozen`, the user's decision)**; they rerun the breadth set (`ATTE_PIPELINE=v1.1|v2.1`), checked with `eval/check_no_change.py`, and the crashed trials are reported apart. The scored breadth results (items 39 and 40, `eval/results/breadth_mimic-v1_vs_v2.md`) are final and never rescored. v2.1 is the pipeline for later work. The breadth run still waits for item 40's emulability labels (`eval/reference/emulability_rating.xlsx`, converted with `eval/emulability.py from-xlsx`). Never write those answers or reasons for them. When a rule says the trial fails at a paused review, `replay stop` ends it as `stopped` (a failure) with the user's reason; only on the user's decision. Rule-decided reviews are labelled `rule` and the report says RULE-GUIDED REVIEW: never present them as clinician or investigator review.

The Clinician agent (`agents/clinician.py`, 2026-11-01) proposes confounders from a result-blind PubMed literature (`agentic-tte literature`; SCORING.md changelog item 29). It is tested only with a scripted model so far.
- Never give it the trial's own papers or anything published after the trial's primary completion date.
- Abstracts stay under `runs/` or the cache, never in git.
- Its proposals are drafts for design review. Report its confounder score against the references as "Trialist + Clinician", with the item 29 disclosure.
- Its surrogate answers (`agents/surrogates.py`, `replay start --surrogates`) are proposals for concept review: concept IDs come only from the vocabulary, never from the model, and `AutoApprove` keeps them only with `accept_surrogates`, labelled. Never present an auto-accepted surrogate as reviewed.

Rules for the graph:
- Keep the state and interrupt payloads plain JSON (`model_dump(mode="json")`).
- Routing lives in the Supervisor (`agents/supervisor.py`, 2026-11-20): every node returns to it, and it records each route with its reason. Add new routes and loops there, never as graph edges, and never let a route skip a review, the Protocol Auditor or the gate.
- The Statistician ↔ Clinician loop (`agents/balance_advice.py`) is result-blind: it acts only on the balance check, which reads treatment and confounders before any outcome model. Never give the Clinician an outcome, event count or estimate, and never route a run back to the design because of an estimate. A scored run must say whether the loop was on; `AutoApprove` applies its advice only with `accept_balance`, labelled.
- Never put the database connection or patient rows in the state.

The Phase 2 exit criterion is met on synthetic data (2026-10-26; `eval/results/phase2_replay.md`). Three trials were replayed end to end from the real qwen3:32b Phase 0 drafts, and every primary CI covers the planted marginal truth. The reviews were scripted, not clinical: never describe them as clinician review.

Reports now need sign-off (status `signed_off` or `returned`). Batch benchmarks use `AutoApprove`: their reports are labelled auto-approved, with status `auto_approved`. Never present an auto-approved run as reviewed or signed off.

Concept search expands abbreviations only from the protocol's own text and from reviewer-approved list entries. The shipped seed list (`omop/resources/abbreviations.json`) is unapproved: never mark its entries approved on a person's behalf.

**MIMIC-IV 3.1 is in OMOP CDM 5.4** (2026-10-27, job 19365483; `$ATTE_OMOP_DIR/mimiciv-3.1-cdm54-19365483.duckdb`, results in PLAN.md §16).
- Labs start from the OHDSI MIMIC-IV lab-to-LOINC map (`--ohdsi-mimic`, `ATTE_OHDSI_MIMIC`).
- All four item reviews were done by the user (reviewer Samrat Kumar Dey). The reviewed maps live in `$ATTE_OMOP_DIR/review/`.
- Confirm any hand-chosen concept ID by name against the vocabulary before a run: a pasted ID once lost its first digit.

Next (user, 2026-10-27): finish the Replay on MIMIC first, at parity with EmulatRx and then beyond it (PLAN.md §17).
- Pre-register the scoring and the trial-selection rule before any MIMIC estimate is seen.
- Then CREST-2 on the user's Oracle Health EHR (OMOP), building on their Protocol2TTE paper.
- Only 2 of EmulatRx's 10 MIMIC trials have a numeric published estimate (`eval/reference/replay_trials.json`). Never claim RCT agreement for a trial without a published result.
- Nothing shown before the analysis may split outcomes by arm: the gate and attrition report give patients per arm and pooled events only (SCORING.md S8, item 31). S8 applies at the gate (`--s8`); a trial below it at its first gate leaves the set (`excluded_s8`), never a quiet drop.
- The MIMIC core run goes through `hpc/replay_core.sh` with the settings in SCORING.md item 31 (confirmed by the user, 2026-11-20). Any change to them is a new item, made before the trials it affects are run. Reviews are the user's (investigator review), never clinician review.
- Agreement is computed only by the Concordance agent (`agents/concordance.py`, `eval/score_concordance.py`; SCORING.md item 30). Never confirm a trial's arm orientation on the user's behalf, never change a published estimate to fit the emulation, and never report the endpoint as final while orientations await confirmation.

Phase 1 core is done (PLAN.md §13): the synthetic OMOP generator (`agentic_tte/synth/`) and the statistics port (`agentic_tte/stats/`), recovery-tested against potential-outcome truth.
- Truth for any estimator is the marginal effect in the population it estimates (`Cohort.truth_in`), never the planted conditional HR.
- Open: a Monte Carlo over seeds and a doubly robust estimator.
- Done: bootstrap CIs for RR, OR and RD (`stats/bootstrap.py`, R4). Scored runs use 500 resamples (the CLI default).
- This PC's `.venv` sits in OneDrive, which can lock files during `uv add`. If it does, rerun once the lock clears; Hellbender is unaffected.
