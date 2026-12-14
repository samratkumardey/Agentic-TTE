# Held-out breadth test: pipeline v1 vs v2 on MIMIC-IV (SCORING.md items 39 and 40)

Autonomous arm only (items 33 to 36; `hpc/replay_autonomous.sh` with `ATTE_SET=breadth`). Every review was decided by rule and auto-approved; nothing here was reviewed by a clinician or an investigator.

- **Pipeline:** v1 (the frozen item 33 to 36 settings) and v2 (frozen 2026-12-13 at `fd91e4a`, tag `pipeline-v2-frozen`). The run script refused to start unless `agentic_tte` matched the tag and the emulability labels were complete.
- **Inputs:** both versions used the same qwen3:32b Trialist drafts (`runs/exit-A100-breadth`, 10/10 in both replicates, identical) and Clinician v4 sheets (`runs/exit-A100-breadth-clinician-v4`, 10/10, identical replicates, literature cut off at each trial's primary completion date).
- **Hardware:** A100 80GB PCIe, interactive, 2026-12-13.
- **Data:** MIMIC-IV 3.1 in OMOP CDM 5.4.
- **Blinding:** no breadth trial had been run by any version before v2 was frozen. No estimate was opened until both versions had finished and the user had confirmed the orientations (2026-12-13: "Yes, all three same"; `eval/reference/orientations_mimic-breadth-v*.json`). Item 37's sensitivity analyses ran before the estimates were opened (2026-12-14, CPU, interactive).
- **Scoring:** `eval/score_concordance.py` and `eval/compare_arms.py --set breadth` (2026-12-14). The full tables are in `runs/results/` on Hellbender.

## Run status per trial

| Trial | v1 | v2 |
|---|---|---|
| NCT02467621 SUP-ICU | crashed (software: the balance check met two confounder columns with the same name) | crashed (same error) |
| NCT05277896 RSI | analysed | analysed |
| NCT00314704 SOAP II | stopped | stopped |
| NCT03096314 VIOLET | no analysis | no analysis |
| NCT02509078 ROSE | excluded_s8 | excluded_s8 |
| NCT04010630 BICARICU-2 | crashed (software: a "between" value with one bound missing stopped the compiler) | analysed |
| NCT03872011 (hydrocortisone, vitamin C, thiamine) | stopped | stopped |
| NCT00148278 CATS | excluded_s8 | excluded_s8 |
| NCT01760967 DESIRE | stopped | stopped |
| NCT01284452 (Tongyoo) | blocked | blocked |

The crashes are counted as failures of the arm (item 33). They were not fixed: the code was frozen and the breadth set is held out.

## Primary endpoint (item 39): standardized-difference agreement, failures counted

Eight trials are scored; CATS and ROSE left the set by S8 at their first gate, in both versions.

| | v1 | v2 |
|---|---|---|
| Standardized-difference agreement | 0/8 (0%, exact 95% CI 0–37%) | 2/8 (25%, 3–65%) |
| Estimate agreement | 0/8 | 1/8 |
| Regulatory agreement | 0/8 | 2/8 |
| Direction agreement | 0/8 | 2/8 |
| Failures (no estimate) | 8 | 6 |

**Paired comparison:** v1 agrees on neither discordant trial and v2 on both (2 discordant pairs). Exact McNemar p = 0.5. The difference is not significant; with 8 trials the test has little power.

### The two trials with an estimate

| Trial | Published | v2 emulation | z | Std. diff | Estimate | Regulatory | Direction |
|---|---|---|---|---|---|---|---|
| RSI | RD −0.8 points (−4.5 to 2.9), ketamine vs etomidate | −2.19 (−11.8 to 7.45) | −0.26 | yes | yes | yes | yes |
| BICARICU-2 | RD 0.4 points (−7.2 to 8.0), bicarbonate vs control | 23.6 (−3.01 to 50.1) | 1.64 | yes | no | yes | yes |

- **RSI:** v2 agrees on every measure. Under S-MI (item 37) it agrees again: −1.95 (−11.1 to 7.2).
- **BICARICU-2:** v2's agreement rests on a wide interval; the point estimate is 23 points from the trial's.
  - Under the item 37 sensitivity analyses the interval narrows and excludes zero: S-W untruncated 21.1 (1.7 to 40.4); per-arm truncation 21.4 (1.83 to 40.9); overlap weights 19.0 (4.3 to 33.7); S-MI 24.4 (8.02 to 40.8).
  - Standardized-difference agreement holds only in the untruncated analysis (z = 1.95) and is lost in the other three.
  - This agreement comes from imprecision and is reported as such.
- **v1 on RSI:** the run analysed RSI but produced no risk difference ("no risk measures, bootstrap not run"), so the primary scores it as a failure. Under S-MI, v1's estimate was −6.29 (−15.8 to 3.25), which agrees on standardized difference, regulatory and direction.

## Sensitivity analyses (item 37), standardized-difference agreement

Secondary; the primary above is the scored result.

| | v1 | v2 |
|---|---|---|
| S-W untruncated | 0/8 | 1/8 (BICARICU-2) |
| S-W per-arm truncation | 0/8 | 0/8 |
| S-W overlap weights (ATO) | 0/8 | 0/8 |
| S-MI | 1/8 (RSI) | 1/8 (RSI) |

RSI's S-W variants were not estimable in either version.

## Disclosures

- **The bootstrap note on v2's estimates.** The scorer notes "bootstrap 200 resamples, seed None: not the pre-registered 500 / 20261027". v2's primary is item 39's S-MI: 20 imputations, seed 20261204, 200 resamples per imputation, pooled. Those are item 39's pre-registered settings. The note comes from the scorer's R4 check, written for v1. It is disclosed, not changed: the scorer is part of the frozen package.
- **Item 9's recompute of the breadth set after the S8 exclusions (CATS, ROSE) is not performed** (the user's decision, 2026-12-14). The held-out set stays the 10 trials fixed before the run, with CATS and ROSE reported apart, as was done for the core set.
- **Small set.** With 8 scored trials, every interval is wide; no result here is described as significant.

## Item 40: right decision per trial (secondary)

Scored with `eval/score_emulability.py` (2026-12-14) against the clinician's labels (E-A, frozen at `3cddc70` before any breadth run). Two of the eight scored trials are labelled emulable (RSI, SOAP II); six are not. CATS and ROSE are reported apart (S8).

### E-B: the pipeline's decision

| Trial | Label | v1 | v2 |
|---|---|---|---|
| RSI | emulable | correct pass | correct pass |
| SOAP II | emulable | wrong refusal | wrong refusal |
| BICARICU-2 | not emulable | correct refusal (crash) | **wrong pass** |
| SUP-ICU | not emulable | correct refusal (crash) | correct refusal (crash) |
| VIOLET | not emulable | correct refusal | correct refusal |
| NCT03872011 | not emulable | correct refusal | correct refusal |
| DESIRE | not emulable | correct refusal | correct refusal |
| Tongyoo (NCT01284452) | not emulable | correct refusal | correct refusal |

| | v1 | v2 |
|---|---|---|
| Sensitivity (passes among emulable trials) | 1/2 (50%, exact 95% CI 1–99%) | 1/2 (50%, 1–99%) |
| Specificity (refusals among trials not emulable) | 6/6 (100%, 54–100%) | 5/6 (83%, 36–100%) |
| Gate alone, runs that reached it: sensitivity | 1/1 | 1/1 |
| Gate alone, runs that reached it: specificity | 1/2 | 1/3 |

- **v2's only wrong pass is BICARICU-2:** the trial whose RCT agreement rests on a wide interval (see above).
- **Two of v1's correct refusals are crashes,** so they are right by accident. Without them, v1's specificity would be 4/4.
- **The gate alone passed most trials the clinician labels not emulable** that reached it (VIOLET in both versions, BICARICU-2 in v2). Most correct refusals came from later steps: no analysis frame, design stops and crashes.

### E-C: why each refusal happened (the fixed rule in item 40)

| | v1 (7 refusals) | v2 (6 refusals) |
|---|---|---|
| Data limitation | 1 | 1 |
| Expressibility | 3 | 3 |
| Design | 0 | 0 |
| Software | 2 | 1 |
| Unclassified | 1 | 1 |

- **Placed by the rule:** 6/7 refusals (v1) and 5/6 (v2). The unclassified one, NCT03872011, stopped with no stop reason in its result.
- **Caveat on the reason text:** for the three stopped runs (SOAP II, DESIRE, NCT03872011), `result.json` holds no stop reason. The rule therefore read the report's audit warning ("no analysis frame: the start of treatment was not checked"), which may not be what stopped the run. The categories are reported as the rule gives them and are not changed by hand.
- **A traceability gap:** a stopped run should record why it stopped. The frozen pipeline is not changed for this.

### E-D: RCT agreement among the emulable trials

| | v1 | v2 |
|---|---|---|
| Standardized difference, refusals as disagreement | 0/2 | 1/2 (RSI) |
| Standardized difference, analysed emulable trials only | – (0 with an estimate) | 1/1 |
| Estimate, regulatory and direction agreement | as above | as above |

v1 counts RSI as a pass in E-B: it was analysed. But v1 produced no risk difference for RSI, so RSI has no estimate in E-D.

## Summary in one paragraph

On ten held-out trials, v2 agreed with the RCT on 2 of 8 scored trials and v1 on none (McNemar p = 0.5, not significant). Of the two v2 agreements, RSI is robust, while BICARICU-2 comes from imprecision on a trial the clinician labelled not emulable.

Against the clinician's labels, both versions refused nearly every trial that cannot be emulated in MIMIC-IV: specificity 6/6 for v1 (two by crash) and 5/6 for v2. Both found one of the two emulable trials (RSI) and wrongly refused the other (SOAP II).

The Data Support Gate alone let through most non-emulable trials that reached it; later steps refused them. All of these intervals are wide: eight trials cannot show a significant difference.
