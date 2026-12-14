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
- **Item 9's recompute of the breadth set after the S8 exclusions (CATS, ROSE)** has not been performed. Whether and how it applies to the held-out set is the user's decision.
- **Small set.** With 8 scored trials, every interval is wide; no result here is described as significant.

## Item 40: right decision per trial

To be added from `eval/score_emulability.py` (E-B to E-D against the clinician's labels).
