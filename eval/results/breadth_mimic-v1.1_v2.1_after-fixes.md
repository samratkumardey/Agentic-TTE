# Breadth set after the crash fixes (SCORING item 41, step 7)

Secondary, reported beside the primary breadth result (`breadth_mimic-v1_vs_v2.md`: v1 0/8, v2 2/8), never in its place.
- **Pipelines:** v1.1 and v2.1 are v1 and v2 with three crash fixes only, frozen at `40904ba` (tag `pipeline-v2.1-frozen`).
- **Runs:** `runs/mimic-breadth-v1.1`, `runs/mimic-breadth-v2.1` (Hellbender).
- **Scoring:** done 2026-12-15 by `eval/score_concordance.py`, `eval/score_emulability.py` and `eval/trial_ledger.py`, with orientations confirmed by the user beforehand (`eval/reference/orientations_mimic-breadth-v1.1.json`, `-v2.1.json`).
- **Reviews:** all automatic (auto-approved); none is clinician review.

## The trials the fixes changed

**SUP-ICU** (labelled not emulable; trial RR 1.02, 0.91 to 1.13, pantoprazole vs placebo):

| Analysis | v1.1 | Std. diff agree | v2.1 | Std. diff agree |
|---|---|---|---|---|
| Primary | 1.57 (0.88 to 2.80) | yes | 1.40 (1.25 to 1.56) | no |
| S-W untruncated | 1.26 (1.18 to 1.34) | no | 1.20 (1.13 to 1.27) | no |
| S-W per-arm truncation | 1.31 (1.24 to 1.38) | no | 1.26 (1.19 to 1.33) | no |
| S-W overlap weights (ATO) | 1.25 (1.18 to 1.32) | no | 1.18 (1.13 to 1.25) | no |
| S-MI | 2.10 (0.60 to 7.29) | yes | 1.64 (0.62 to 4.34) | yes |

- Both versions lean toward harm.
- v1.1's agreement rests on a wide interval and is lost in three of four sensitivity analyses.
- v2.1 does not agree; only the wide S-MI interval covers the trial.
- The emulated comparator is "Normal saline" (the trial's placebo). In MIMIC-IV that is not the same as receiving no proton pump inhibitor; noted for reading the estimate.

**BICARICU-2 under v1.1:** stopped at the audit (A-c, time zero after treatment start), a correct refusal.

## Totals after the fixes

| | v1 (primary) | v1.1 | v2 (primary) | v2.1 |
|---|---|---|---|---|
| Standardized-difference agreement | 0/8 | 1/8 (SUP-ICU) | 2/8 | 2/8 (RSI, BICARICU-2) |
| Specificity (refused when not emulable) | 6/6 | 5/6 | 5/6 | 4/6 |
| Sensitivity (emulated when emulable) | 1/2 | 1/2 | 1/2 | 1/2 |
| Gate's own specificity (runs that reached it) | – | 1/3 | – | 1/4 |
| Reached the gate / analysed | – | 6 / 2 of 10 | – | 7 / 3 of 10 |

- **RSI:** under v1.1 it is analysed but gives no risk measure, as under v1; it counts as a failure.
- **What the fixes did:** they turned crashes into decisions. One became a correct refusal (BICARICU-2, v1.1), and SUP-ICU became a wrong pass in both versions. Specificity falls because both crashes had been correct refusals by accident.

## Per-trial ledger (v1.1 and v2.1)

Criteria are given as compiled / not compiled / not emulable.

| Trial | Label | v1.1 status (reached) | v2.1 status (reached) | Criteria v1.1 / v2.1 | Why it stopped |
|---|---|---|---|---|---|
| SUP-ICU | not | analysed | analysed | 3/7/1, 3/7/1 | – |
| RSI | emulable | analysed (no risk measure) | analysed | 2/9/2, 2/9/2 | – |
| SOAP II | emulable | stopped (audit) | stopped (audit) | 1/3/0 | Audit A-d |
| VIOLET | not | no frame (gate) | no frame (gate) | 4/6/3, 3/7/3 | Vitamin D3 has no approved concept set |
| ROSE | not | excluded_s8 (gate) | excluded_s8 (gate) | 6/16/4 | Below S8, reported apart |
| BICARICU-2 | not | stopped (audit) | analysed | 5/6/7, 4/7/7 | v1.1: audit A-c |
| NCT03872011 | not | stopped (audit) | stopped (audit) | 5/4/1 | Audit A-j |
| CATS | not | excluded_s8 (gate) | excluded_s8 (gate) | 6/9/1 | Below S8, reported apart |
| DESIRE | not | stopped (audit) | stopped (audit) | 5/3/1 | Audit A-d |
| Tongyoo (NCT01284452) | not | blocked (gate) | blocked (gate) | 8/0/1 | Red gate: no eligible patients |

**Notes on these outputs:**
- **Core-set tables:** the scorers' core-set tables for these folders show 0/12 only because the breadth folders hold no core runs. They are not a result.
- **S8:** item 9's recompute for CATS and ROSE is not performed.
- **Unplaced refusals:** E-C leaves audit stops A-c and A-j unclassified, because its word rule does not place audit codes.
