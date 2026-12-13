# Agreement with the trials (eval/SCORING.md R4)

Run `runs/mimic-autonomous-2`. Each set is reported on its own and never pooled. A trial that did not reach an estimate counts as no agreement on every binary metric.

## Core set (primary agreement set)

**Standardized difference agreement:** 1/11 (9%), exact 95% CI 0–41%
**Pooled ratio of ratios** (3 ratio-measure trials, random effects, REML): 3.28 (2.45–4.39), τ² 0.000

Secondary: estimate agreement 0/11 (0%), regulatory 1/11 (9%), direction 1/11 (9%). Failures 6; orientation awaiting confirmation 0 (not in the denominator); left the set by S8 1 (the set must be recomputed).

| Trial | Trial result | Emulation | z | Std. diff | Estimate | Regulatory | Direction | ROR | CI width | Notes |
|---|---|---|---|---|---|---|---|---|---|---|
| ACURASYS | HR (adjusted for PaO2:FiO2, plateau pressure, SAPS II) 0.68 (0.48 to 0.98), cisatracurium vs placebo | 2.03 (1.8 to 2.3) | 5.69 | no | no | no | no | 2.99 (2.05–4.37) | 1.28 | auto-approved run: not reviewed by a person |
| CRISTAL | RR 0.96 (0.88 to 1.04), colloids vs crystalloids | – | – | no | no | no | no | – | – | the run reached no estimate (status auto_approved); auto-approved run: not reviewed by a person |
| APROCCHSS | RR 0.88 (0.78 to 0.99), hydrocortisone + fludrocortisone vs placebo | – | – | no | no | no | no | – | – | S8 not met at the first gate: the trial leaves the agreement set, and the set is recomputed by the outcome-blind rule (SCORING.md item 9) |
| CHEST | RR 1.06 (0.96 to 1.18), hydroxyethyl starch vs saline | – | – | no | no | no | no | – | – | no signed-off report (status blocked) |
| ADRENAL | OR 0.95 (0.82 to 1.1), hydrocortisone vs placebo | 3.76 (2.39 to 5.9) | 5.68 | no | no | no | no | 3.96 (2.46–6.36) | 2.46 | auto-approved run: not reviewed by a person |
| HYDRAREA | RD (percentage points) -1.8 (-12.3 to 8.9), saline vs bicarbonate (as reported: saline 33.3%, bicarbonate 35.1%) | – | – | no | no | no | no | – | – | the run reached no estimate (status auto_approved); auto-approved run: not reviewed by a person |
| BICAR-ICU | RD (percentage points) -5.5 (-15.2 to 4.2), bicarbonate vs control | – | – | no | no | no | no | – | – | the run reached no estimate (status auto_approved); auto-approved run: not reviewed by a person |
| CAPE COD | RD (percentage points) -5.6 (-9.6 to -1.7), hydrocortisone vs placebo | 8.78 (-1.86 to 19.4) | 2.48 | no | no | no | no | – | 21.29 | auto-approved run: not reviewed by a person |
| STARRT-AKI | RR 1 (0.93 to 1.09), accelerated vs standard RRT initiation | 1.66 (0.25 to 11) | 0.52 | yes | no | yes | yes | 1.66 (0.25–11.04) | 44.11 | auto-approved run: not reviewed by a person |
| EvK | RD in survival (percentage points) -7.8 (-13 to -2.4), etomidate vs ketamine | 4.33 (-4.72 to 13.4) | 2.27 | no | no | no | no | – | 18.10 | auto-approved run: not reviewed by a person; the trial's RD is in survival: compared with −RD of the event risk |
| ECLS-SHOCK | RR 0.98 (0.8 to 1.19), ECLS vs usual care | – | – | no | no | no | no | – | – | the run reached no estimate (status auto_approved); auto-approved run: not reviewed by a person |
| LOVIT | RR 1.21 (1.04 to 1.4), vitamin C vs placebo | – | – | no | no | no | no | – | – | the run reached no estimate (status auto_approved); auto-approved run: not reviewed by a person |

## Breadth set (secondary, exploratory)

**Standardized difference agreement:** 0/10 (0%), exact 95% CI 0–31%

Secondary: estimate agreement 0/10 (0%), regulatory 0/10 (0%), direction 0/10 (0%). Failures 10; orientation awaiting confirmation 0 (not in the denominator); left the set by S8 0.

| Trial | Trial result | Emulation | z | Std. diff | Estimate | Regulatory | Direction | ROR | CI width | Notes |
|---|---|---|---|---|---|---|---|---|---|---|
| CATS | RR 0.86 (0.65 to 1.14), norepinephrine + dobutamine vs epinephrine | – | – | no | no | no | no | – | – | no run |
| SOAP II | OR 1.17 (0.97 to 1.42), dopamine vs norepinephrine | – | – | no | no | no | no | – | – | no run |
| Hydrocortisone in sepsis-associated ARDS (Tongyoo) | HR (adjusted) 0.8 (0.46 to 1.41), hydrocortisone vs placebo | – | – | no | no | no | no | – | – | no run |
| DESIRE | HR 0.69 (0.38 to 1.22), dexmedetomidine vs no dexmedetomidine | – | – | no | no | no | no | – | – | no run |
| SUP-ICU | RR 1.02 (0.91 to 1.13), pantoprazole vs placebo | – | – | no | no | no | no | – | – | no run |
| ROSE | RD (percentage points) -0.3 (-6.4 to 5.9), early cisatracurium vs usual care | – | – | no | no | no | no | – | – | no run |
| VIOLET | RD (percentage points) 2.9 (-2.1 to 7.9), vitamin D3 vs placebo | – | – | no | no | no | no | – | – | no run |
| Hydrocortisone, vitamin C and thiamine in septic shock | HR 1.08 (0.8 to 1.46), intervention vs placebo | – | – | no | no | no | no | – | – | no run |
| BICARICU-2 | RD (percentage points) 0.4 (-7.2 to 8), bicarbonate vs control | – | – | no | no | no | no | – | – | no run |
| RSI | RD (percentage points, adjusted for site) -0.8 (-4.5 to 2.9), ketamine vs etomidate | – | – | no | no | no | no | – | – | no run |

# Sensitivity analyses (SCORING.md item 37)

Secondary and pre-specified; the primary above stays the scored result. Overlap weights estimate the average effect in the overlap population (ATO), not the ATE.

## S-W untruncated

Run `runs/mimic-autonomous-2`. Each set is reported on its own and never pooled. A trial that did not reach an estimate counts as no agreement on every binary metric.

### Core set (primary agreement set)

**Standardized difference agreement:** 0/11 (0%), exact 95% CI 0–28%
**Pooled ratio of ratios** (3 ratio-measure trials, random effects, REML): 3.01 (1.39–6.50), τ² 0.366

Secondary: estimate agreement 0/11 (0%), regulatory 0/11 (0%), direction 0/11 (0%). Failures 6; orientation awaiting confirmation 0 (not in the denominator); left the set by S8 1 (the set must be recomputed).

| Trial | Trial result | Emulation | z | Std. diff | Estimate | Regulatory | Direction | ROR | CI width | Notes |
|---|---|---|---|---|---|---|---|---|---|---|
| ACURASYS | HR (adjusted for PaO2:FiO2, plateau pressure, SAPS II) 0.68 (0.48 to 0.98), cisatracurium vs placebo | 2.24 (2.03 to 2.47) | 6.31 | no | no | no | no | 3.29 (2.27–4.77) | 1.22 | auto-approved run: not reviewed by a person; SCORING item 37 settings (S-W 500 resamples, S-MI 200 per imputation) |
| CRISTAL | RR 0.96 (0.88 to 1.04), colloids vs crystalloids | – | – | no | no | no | no | – | – | the run reached no estimate (status auto_approved); auto-approved run: not reviewed by a person |
| APROCCHSS | RR 0.88 (0.78 to 0.99), hydrocortisone + fludrocortisone vs placebo | – | – | no | no | no | no | – | – | S8 not met at the first gate: the trial leaves the agreement set, and the set is recomputed by the outcome-blind rule (SCORING.md item 9) |
| CHEST | RR 1.06 (0.96 to 1.18), hydroxyethyl starch vs saline | – | – | no | no | no | no | – | – | no signed-off report (status blocked) |
| ADRENAL | OR 0.95 (0.82 to 1.1), hydrocortisone vs placebo | 6.76 (2.42 to 18.9) | 3.70 | no | no | no | no | 7.12 (2.52–20.12) | 7.82 | auto-approved run: not reviewed by a person; SCORING item 37 settings (S-W 500 resamples, S-MI 200 per imputation) |
| HYDRAREA | RD (percentage points) -1.8 (-12.3 to 8.9), saline vs bicarbonate (as reported: saline 33.3%, bicarbonate 35.1%) | – | – | no | no | no | no | – | – | the run reached no estimate (status auto_approved); auto-approved run: not reviewed by a person |
| BICAR-ICU | RD (percentage points) -5.5 (-15.2 to 4.2), bicarbonate vs control | – | – | no | no | no | no | – | – | the run reached no estimate (status auto_approved); auto-approved run: not reviewed by a person |
| CAPE COD | RD (percentage points) -5.6 (-9.6 to -1.7), hydrocortisone vs placebo | 10.8 (1.74 to 19.8) | 3.26 | no | no | no | no | – | 18.04 | auto-approved run: not reviewed by a person; SCORING item 37 settings (S-W 500 resamples, S-MI 200 per imputation) |
| STARRT-AKI | RR 1 (0.93 to 1.09), accelerated vs standard RRT initiation | 1.6 (1.07 to 2.37) | 2.26 | no | no | no | no | 1.60 (1.06–2.39) | 2.21 | auto-approved run: not reviewed by a person; SCORING item 37 settings (S-W 500 resamples, S-MI 200 per imputation) |
| EvK | RD in survival (percentage points) -7.8 (-13 to -2.4), etomidate vs ketamine | 7.39 (-3.19 to 18) | 2.52 | no | no | no | no | – | 21.15 | auto-approved run: not reviewed by a person; SCORING item 37 settings (S-W 500 resamples, S-MI 200 per imputation); the trial's RD is in survival: compared with −RD of the event risk |
| ECLS-SHOCK | RR 0.98 (0.8 to 1.19), ECLS vs usual care | – | – | no | no | no | no | – | – | the run reached no estimate (status auto_approved); auto-approved run: not reviewed by a person |
| LOVIT | RR 1.21 (1.04 to 1.4), vitamin C vs placebo | – | – | no | no | no | no | – | – | the run reached no estimate (status auto_approved); auto-approved run: not reviewed by a person |

### Breadth set (secondary, exploratory)

**Standardized difference agreement:** 0/10 (0%), exact 95% CI 0–31%

Secondary: estimate agreement 0/10 (0%), regulatory 0/10 (0%), direction 0/10 (0%). Failures 10; orientation awaiting confirmation 0 (not in the denominator); left the set by S8 0.

| Trial | Trial result | Emulation | z | Std. diff | Estimate | Regulatory | Direction | ROR | CI width | Notes |
|---|---|---|---|---|---|---|---|---|---|---|
| CATS | RR 0.86 (0.65 to 1.14), norepinephrine + dobutamine vs epinephrine | – | – | no | no | no | no | – | – | no run |
| SOAP II | OR 1.17 (0.97 to 1.42), dopamine vs norepinephrine | – | – | no | no | no | no | – | – | no run |
| Hydrocortisone in sepsis-associated ARDS (Tongyoo) | HR (adjusted) 0.8 (0.46 to 1.41), hydrocortisone vs placebo | – | – | no | no | no | no | – | – | no run |
| DESIRE | HR 0.69 (0.38 to 1.22), dexmedetomidine vs no dexmedetomidine | – | – | no | no | no | no | – | – | no run |
| SUP-ICU | RR 1.02 (0.91 to 1.13), pantoprazole vs placebo | – | – | no | no | no | no | – | – | no run |
| ROSE | RD (percentage points) -0.3 (-6.4 to 5.9), early cisatracurium vs usual care | – | – | no | no | no | no | – | – | no run |
| VIOLET | RD (percentage points) 2.9 (-2.1 to 7.9), vitamin D3 vs placebo | – | – | no | no | no | no | – | – | no run |
| Hydrocortisone, vitamin C and thiamine in septic shock | HR 1.08 (0.8 to 1.46), intervention vs placebo | – | – | no | no | no | no | – | – | no run |
| BICARICU-2 | RD (percentage points) 0.4 (-7.2 to 8), bicarbonate vs control | – | – | no | no | no | no | – | – | no run |
| RSI | RD (percentage points, adjusted for site) -0.8 (-4.5 to 2.9), ketamine vs etomidate | – | – | no | no | no | no | – | – | no run |

## S-W per-arm truncation

Run `runs/mimic-autonomous-2`. Each set is reported on its own and never pooled. A trial that did not reach an estimate counts as no agreement on every binary metric.

### Core set (primary agreement set)

**Standardized difference agreement:** 0/11 (0%), exact 95% CI 0–28%
**Pooled ratio of ratios** (3 ratio-measure trials, random effects, REML): 3.12 (1.53–6.35), τ² 0.359

Secondary: estimate agreement 0/11 (0%), regulatory 0/11 (0%), direction 0/11 (0%). Failures 6; orientation awaiting confirmation 0 (not in the denominator); left the set by S8 1 (the set must be recomputed).

| Trial | Trial result | Emulation | z | Std. diff | Estimate | Regulatory | Direction | ROR | CI width | Notes |
|---|---|---|---|---|---|---|---|---|---|---|
| ACURASYS | HR (adjusted for PaO2:FiO2, plateau pressure, SAPS II) 0.68 (0.48 to 0.98), cisatracurium vs placebo | 2.23 (2.02 to 2.46) | 6.30 | no | no | no | no | 3.28 (2.27–4.75) | 1.22 | auto-approved run: not reviewed by a person; SCORING item 37 settings (S-W 500 resamples, S-MI 200 per imputation) |
| CRISTAL | RR 0.96 (0.88 to 1.04), colloids vs crystalloids | – | – | no | no | no | no | – | – | the run reached no estimate (status auto_approved); auto-approved run: not reviewed by a person |
| APROCCHSS | RR 0.88 (0.78 to 0.99), hydrocortisone + fludrocortisone vs placebo | – | – | no | no | no | no | – | – | S8 not met at the first gate: the trial leaves the agreement set, and the set is recomputed by the outcome-blind rule (SCORING.md item 9) |
| CHEST | RR 1.06 (0.96 to 1.18), hydroxyethyl starch vs saline | – | – | no | no | no | no | – | – | no signed-off report (status blocked) |
| ADRENAL | OR 0.95 (0.82 to 1.1), hydrocortisone vs placebo | 5.37 (3.91 to 7.36) | 9.75 | no | no | no | no | 5.65 (3.99–8.00) | 1.88 | auto-approved run: not reviewed by a person; SCORING item 37 settings (S-W 500 resamples, S-MI 200 per imputation) |
| HYDRAREA | RD (percentage points) -1.8 (-12.3 to 8.9), saline vs bicarbonate (as reported: saline 33.3%, bicarbonate 35.1%) | – | – | no | no | no | no | – | – | the run reached no estimate (status auto_approved); auto-approved run: not reviewed by a person |
| BICAR-ICU | RD (percentage points) -5.5 (-15.2 to 4.2), bicarbonate vs control | – | – | no | no | no | no | – | – | the run reached no estimate (status auto_approved); auto-approved run: not reviewed by a person |
| CAPE COD | RD (percentage points) -5.6 (-9.6 to -1.7), hydrocortisone vs placebo | 11 (2.39 to 19.7) | 3.43 | no | no | no | no | – | 17.31 | auto-approved run: not reviewed by a person; SCORING item 37 settings (S-W 500 resamples, S-MI 200 per imputation) |
| STARRT-AKI | RR 1 (0.93 to 1.09), accelerated vs standard RRT initiation | 1.61 (1.09 to 2.37) | 2.35 | no | no | no | no | 1.61 (1.08–2.39) | 2.18 | auto-approved run: not reviewed by a person; SCORING item 37 settings (S-W 500 resamples, S-MI 200 per imputation) |
| EvK | RD in survival (percentage points) -7.8 (-13 to -2.4), etomidate vs ketamine | 5.01 (-4.66 to 14.7) | 2.28 | no | no | no | no | – | 19.32 | auto-approved run: not reviewed by a person; SCORING item 37 settings (S-W 500 resamples, S-MI 200 per imputation); the trial's RD is in survival: compared with −RD of the event risk |
| ECLS-SHOCK | RR 0.98 (0.8 to 1.19), ECLS vs usual care | – | – | no | no | no | no | – | – | the run reached no estimate (status auto_approved); auto-approved run: not reviewed by a person |
| LOVIT | RR 1.21 (1.04 to 1.4), vitamin C vs placebo | – | – | no | no | no | no | – | – | the run reached no estimate (status auto_approved); auto-approved run: not reviewed by a person |

### Breadth set (secondary, exploratory)

**Standardized difference agreement:** 0/10 (0%), exact 95% CI 0–31%

Secondary: estimate agreement 0/10 (0%), regulatory 0/10 (0%), direction 0/10 (0%). Failures 10; orientation awaiting confirmation 0 (not in the denominator); left the set by S8 0.

| Trial | Trial result | Emulation | z | Std. diff | Estimate | Regulatory | Direction | ROR | CI width | Notes |
|---|---|---|---|---|---|---|---|---|---|---|
| CATS | RR 0.86 (0.65 to 1.14), norepinephrine + dobutamine vs epinephrine | – | – | no | no | no | no | – | – | no run |
| SOAP II | OR 1.17 (0.97 to 1.42), dopamine vs norepinephrine | – | – | no | no | no | no | – | – | no run |
| Hydrocortisone in sepsis-associated ARDS (Tongyoo) | HR (adjusted) 0.8 (0.46 to 1.41), hydrocortisone vs placebo | – | – | no | no | no | no | – | – | no run |
| DESIRE | HR 0.69 (0.38 to 1.22), dexmedetomidine vs no dexmedetomidine | – | – | no | no | no | no | – | – | no run |
| SUP-ICU | RR 1.02 (0.91 to 1.13), pantoprazole vs placebo | – | – | no | no | no | no | – | – | no run |
| ROSE | RD (percentage points) -0.3 (-6.4 to 5.9), early cisatracurium vs usual care | – | – | no | no | no | no | – | – | no run |
| VIOLET | RD (percentage points) 2.9 (-2.1 to 7.9), vitamin D3 vs placebo | – | – | no | no | no | no | – | – | no run |
| Hydrocortisone, vitamin C and thiamine in septic shock | HR 1.08 (0.8 to 1.46), intervention vs placebo | – | – | no | no | no | no | – | – | no run |
| BICARICU-2 | RD (percentage points) 0.4 (-7.2 to 8), bicarbonate vs control | – | – | no | no | no | no | – | – | no run |
| RSI | RD (percentage points, adjusted for site) -0.8 (-4.5 to 2.9), ketamine vs etomidate | – | – | no | no | no | no | – | – | no run |

## S-W overlap weights (ATO)

Run `runs/mimic-autonomous-2`. Each set is reported on its own and never pooled. A trial that did not reach an estimate counts as no agreement on every binary metric.

### Core set (primary agreement set)

**Standardized difference agreement:** 0/11 (0%), exact 95% CI 0–28%
**Pooled ratio of ratios** (3 ratio-measure trials, random effects, REML): 2.43 (1.48–4.00), τ² 0.163

Secondary: estimate agreement 0/11 (0%), regulatory 0/11 (0%), direction 0/11 (0%). Failures 6; orientation awaiting confirmation 0 (not in the denominator); left the set by S8 1 (the set must be recomputed).

| Trial | Trial result | Emulation | z | Std. diff | Estimate | Regulatory | Direction | ROR | CI width | Notes |
|---|---|---|---|---|---|---|---|---|---|---|
| ACURASYS | HR (adjusted for PaO2:FiO2, plateau pressure, SAPS II) 0.68 (0.48 to 0.98), cisatracurium vs placebo | 1.74 (1.6 to 1.89) | 5.01 | no | no | no | no | 2.55 (1.77–3.69) | 1.18 | auto-approved run: not reviewed by a person; SCORING item 37 settings (S-W 500 resamples, S-MI 200 per imputation) |
| CRISTAL | RR 0.96 (0.88 to 1.04), colloids vs crystalloids | – | – | no | no | no | no | – | – | the run reached no estimate (status auto_approved); auto-approved run: not reviewed by a person |
| APROCCHSS | RR 0.88 (0.78 to 0.99), hydrocortisone + fludrocortisone vs placebo | – | – | no | no | no | no | – | – | S8 not met at the first gate: the trial leaves the agreement set, and the set is recomputed by the outcome-blind rule (SCORING.md item 9) |
| CHEST | RR 1.06 (0.96 to 1.18), hydroxyethyl starch vs saline | – | – | no | no | no | no | – | – | no signed-off report (status blocked) |
| ADRENAL | OR 0.95 (0.82 to 1.1), hydrocortisone vs placebo | 3.44 (2.63 to 4.5) | 8.26 | no | no | no | no | 3.62 (2.67–4.92) | 1.71 | auto-approved run: not reviewed by a person; SCORING item 37 settings (S-W 500 resamples, S-MI 200 per imputation) |
| HYDRAREA | RD (percentage points) -1.8 (-12.3 to 8.9), saline vs bicarbonate (as reported: saline 33.3%, bicarbonate 35.1%) | – | – | no | no | no | no | – | – | the run reached no estimate (status auto_approved); auto-approved run: not reviewed by a person |
| BICAR-ICU | RD (percentage points) -5.5 (-15.2 to 4.2), bicarbonate vs control | – | – | no | no | no | no | – | – | the run reached no estimate (status auto_approved); auto-approved run: not reviewed by a person |
| CAPE COD | RD (percentage points) -5.6 (-9.6 to -1.7), hydrocortisone vs placebo | 14 (6.16 to 21.8) | 4.38 | no | no | no | no | – | 15.66 | auto-approved run: not reviewed by a person; SCORING item 37 settings (S-W 500 resamples, S-MI 200 per imputation) |
| STARRT-AKI | RR 1 (0.93 to 1.09), accelerated vs standard RRT initiation | 1.52 (1.05 to 2.18) | 2.20 | no | no | no | no | 1.52 (1.05–2.20) | 2.07 | auto-approved run: not reviewed by a person; SCORING item 37 settings (S-W 500 resamples, S-MI 200 per imputation) |
| EvK | RD in survival (percentage points) -7.8 (-13 to -2.4), etomidate vs ketamine | 4.39 (-4.86 to 13.6) | 2.24 | no | no | no | no | – | 18.49 | auto-approved run: not reviewed by a person; SCORING item 37 settings (S-W 500 resamples, S-MI 200 per imputation); the trial's RD is in survival: compared with −RD of the event risk |
| ECLS-SHOCK | RR 0.98 (0.8 to 1.19), ECLS vs usual care | – | – | no | no | no | no | – | – | the run reached no estimate (status auto_approved); auto-approved run: not reviewed by a person |
| LOVIT | RR 1.21 (1.04 to 1.4), vitamin C vs placebo | – | – | no | no | no | no | – | – | the run reached no estimate (status auto_approved); auto-approved run: not reviewed by a person |

### Breadth set (secondary, exploratory)

**Standardized difference agreement:** 0/10 (0%), exact 95% CI 0–31%

Secondary: estimate agreement 0/10 (0%), regulatory 0/10 (0%), direction 0/10 (0%). Failures 10; orientation awaiting confirmation 0 (not in the denominator); left the set by S8 0.

| Trial | Trial result | Emulation | z | Std. diff | Estimate | Regulatory | Direction | ROR | CI width | Notes |
|---|---|---|---|---|---|---|---|---|---|---|
| CATS | RR 0.86 (0.65 to 1.14), norepinephrine + dobutamine vs epinephrine | – | – | no | no | no | no | – | – | no run |
| SOAP II | OR 1.17 (0.97 to 1.42), dopamine vs norepinephrine | – | – | no | no | no | no | – | – | no run |
| Hydrocortisone in sepsis-associated ARDS (Tongyoo) | HR (adjusted) 0.8 (0.46 to 1.41), hydrocortisone vs placebo | – | – | no | no | no | no | – | – | no run |
| DESIRE | HR 0.69 (0.38 to 1.22), dexmedetomidine vs no dexmedetomidine | – | – | no | no | no | no | – | – | no run |
| SUP-ICU | RR 1.02 (0.91 to 1.13), pantoprazole vs placebo | – | – | no | no | no | no | – | – | no run |
| ROSE | RD (percentage points) -0.3 (-6.4 to 5.9), early cisatracurium vs usual care | – | – | no | no | no | no | – | – | no run |
| VIOLET | RD (percentage points) 2.9 (-2.1 to 7.9), vitamin D3 vs placebo | – | – | no | no | no | no | – | – | no run |
| Hydrocortisone, vitamin C and thiamine in septic shock | HR 1.08 (0.8 to 1.46), intervention vs placebo | – | – | no | no | no | no | – | – | no run |
| BICARICU-2 | RD (percentage points) 0.4 (-7.2 to 8), bicarbonate vs control | – | – | no | no | no | no | – | – | no run |
| RSI | RD (percentage points, adjusted for site) -0.8 (-4.5 to 2.9), ketamine vs etomidate | – | – | no | no | no | no | – | – | no run |

## S-MI

Run `runs/mimic-autonomous-2`. Each set is reported on its own and never pooled. A trial that did not reach an estimate counts as no agreement on every binary metric.

### Core set (primary agreement set)

**Standardized difference agreement:** 0/11 (0%), exact 95% CI 0–28%
**Pooled ratio of ratios** (2 ratio-measure trials, random effects, REML): 2.49 (1.80–3.43), τ² 0.024

Secondary: estimate agreement 0/11 (0%), regulatory 0/11 (0%), direction 0/11 (0%). Failures 7; orientation awaiting confirmation 0 (not in the denominator); left the set by S8 1 (the set must be recomputed).

| Trial | Trial result | Emulation | z | Std. diff | Estimate | Regulatory | Direction | ROR | CI width | Notes |
|---|---|---|---|---|---|---|---|---|---|---|
| ACURASYS | HR (adjusted for PaO2:FiO2, plateau pressure, SAPS II) 0.68 (0.48 to 0.98), cisatracurium vs placebo | 2.03 (1.8 to 2.3) | 5.69 | no | no | no | no | 2.99 (2.05–4.37) | 1.28 | auto-approved run: not reviewed by a person; SCORING item 37 settings (S-W 500 resamples, S-MI 200 per imputation) |
| CRISTAL | RR 0.96 (0.88 to 1.04), colloids vs crystalloids | – | – | no | no | no | no | – | – | the run reached no estimate (status auto_approved); auto-approved run: not reviewed by a person |
| APROCCHSS | RR 0.88 (0.78 to 0.99), hydrocortisone + fludrocortisone vs placebo | – | – | no | no | no | no | – | – | S8 not met at the first gate: the trial leaves the agreement set, and the set is recomputed by the outcome-blind rule (SCORING.md item 9) |
| CHEST | RR 1.06 (0.96 to 1.18), hydroxyethyl starch vs saline | – | – | no | no | no | no | – | – | no signed-off report (status blocked) |
| ADRENAL | OR 0.95 (0.82 to 1.1), hydrocortisone vs placebo | – | – | no | no | no | no | – | – | S-MI not computed: delta contains nan value(s). Convergence halted. Please see the following tips in the lifelines documentation: https://lifelines.readthedocs.io/en/latest/Examples.html#problems-with-convergence-in-the-cox-proportional-hazard-model; auto-approved run: not reviewed by a person |
| HYDRAREA | RD (percentage points) -1.8 (-12.3 to 8.9), saline vs bicarbonate (as reported: saline 33.3%, bicarbonate 35.1%) | – | – | no | no | no | no | – | – | the run reached no estimate (status auto_approved); auto-approved run: not reviewed by a person |
| BICAR-ICU | RD (percentage points) -5.5 (-15.2 to 4.2), bicarbonate vs control | – | – | no | no | no | no | – | – | the run reached no estimate (status auto_approved); auto-approved run: not reviewed by a person |
| CAPE COD | RD (percentage points) -5.6 (-9.6 to -1.7), hydrocortisone vs placebo | 3.93 (-2.36 to 10.2) | 2.51 | no | no | no | no | – | 12.59 | auto-approved run: not reviewed by a person; SCORING item 37 settings (S-W 500 resamples, S-MI 200 per imputation) |
| STARRT-AKI | RR 1 (0.93 to 1.09), accelerated vs standard RRT initiation | 2.15 (1.6 to 2.88) | 4.95 | no | no | no | no | 2.15 (1.59–2.91) | 1.79 | auto-approved run: not reviewed by a person; SCORING item 37 settings (S-W 500 resamples, S-MI 200 per imputation) |
| EvK | RD in survival (percentage points) -7.8 (-13 to -2.4), etomidate vs ketamine | 4.33 (-4.72 to 13.4) | 2.27 | no | no | no | no | – | 18.10 | auto-approved run: not reviewed by a person; SCORING item 37 settings (S-W 500 resamples, S-MI 200 per imputation); the trial's RD is in survival: compared with −RD of the event risk |
| ECLS-SHOCK | RR 0.98 (0.8 to 1.19), ECLS vs usual care | – | – | no | no | no | no | – | – | the run reached no estimate (status auto_approved); auto-approved run: not reviewed by a person |
| LOVIT | RR 1.21 (1.04 to 1.4), vitamin C vs placebo | – | – | no | no | no | no | – | – | the run reached no estimate (status auto_approved); auto-approved run: not reviewed by a person |

### Breadth set (secondary, exploratory)

**Standardized difference agreement:** 0/10 (0%), exact 95% CI 0–31%

Secondary: estimate agreement 0/10 (0%), regulatory 0/10 (0%), direction 0/10 (0%). Failures 10; orientation awaiting confirmation 0 (not in the denominator); left the set by S8 0.

| Trial | Trial result | Emulation | z | Std. diff | Estimate | Regulatory | Direction | ROR | CI width | Notes |
|---|---|---|---|---|---|---|---|---|---|---|
| CATS | RR 0.86 (0.65 to 1.14), norepinephrine + dobutamine vs epinephrine | – | – | no | no | no | no | – | – | no run |
| SOAP II | OR 1.17 (0.97 to 1.42), dopamine vs norepinephrine | – | – | no | no | no | no | – | – | no run |
| Hydrocortisone in sepsis-associated ARDS (Tongyoo) | HR (adjusted) 0.8 (0.46 to 1.41), hydrocortisone vs placebo | – | – | no | no | no | no | – | – | no run |
| DESIRE | HR 0.69 (0.38 to 1.22), dexmedetomidine vs no dexmedetomidine | – | – | no | no | no | no | – | – | no run |
| SUP-ICU | RR 1.02 (0.91 to 1.13), pantoprazole vs placebo | – | – | no | no | no | no | – | – | no run |
| ROSE | RD (percentage points) -0.3 (-6.4 to 5.9), early cisatracurium vs usual care | – | – | no | no | no | no | – | – | no run |
| VIOLET | RD (percentage points) 2.9 (-2.1 to 7.9), vitamin D3 vs placebo | – | – | no | no | no | no | – | – | no run |
| Hydrocortisone, vitamin C and thiamine in septic shock | HR 1.08 (0.8 to 1.46), intervention vs placebo | – | – | no | no | no | no | – | – | no run |
| BICARICU-2 | RD (percentage points) 0.4 (-7.2 to 8), bicarbonate vs control | – | – | no | no | no | no | – | – | no run |
| RSI | RD (percentage points, adjusted for site) -0.8 (-4.5 to 2.9), ketamine vs etomidate | – | – | no | no | no | no | – | – | no run |
