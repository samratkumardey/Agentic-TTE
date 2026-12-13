# Agreement with the trials (eval/SCORING.md R4)

Run `runs/mimic-secondary`. Each set is reported on its own and never pooled. A trial that did not reach an estimate counts as no agreement on every binary metric.

## Core set (primary agreement set)

**Standardized difference agreement:** 1/10 (10%), exact 95% CI 0–45%
**Pooled ratio of ratios** (3 ratio-measure trials, random effects, REML): 1.68 (0.53–5.32), τ² 0.828

Secondary: estimate agreement 0/10 (0%), regulatory 1/10 (10%), direction 2/10 (20%). Failures 5; orientation awaiting confirmation 0 (not in the denominator); left the set by S8 2 (the set must be recomputed).

| Trial | Trial result | Emulation | z | Std. diff | Estimate | Regulatory | Direction | ROR | CI width | Notes |
|---|---|---|---|---|---|---|---|---|---|---|
| ACURASYS | HR (adjusted for PaO2:FiO2, plateau pressure, SAPS II) 0.68 (0.48 to 0.98), cisatracurium vs placebo | – | – | no | no | no | no | – | – | no signed-off report (status stopped: stopped at the concepts review by SKD (Samrat Kumar Dey): No concept for PaO2/FiO2 and it cannot be computed; PaO2 or FiO2 alone is a different event; fails per RB-C3 answered as RB-C2) |
| CRISTAL | RR 0.96 (0.88 to 1.04), colloids vs crystalloids | 0.729 (0.682 to 0.779) | -5.07 | no | no | no | yes | 0.76 (0.68–0.84) | 1.14 | – |
| APROCCHSS | RR 0.88 (0.78 to 0.99), hydrocortisone + fludrocortisone vs placebo | – | – | no | no | no | no | – | – | S8 not met at the first gate: the trial leaves the agreement set, and the set is recomputed by the outcome-blind rule (SCORING.md item 9) |
| CHEST | RR 1.06 (0.96 to 1.18), hydroxyethyl starch vs saline | – | – | no | no | no | no | – | – | no signed-off report (status blocked) |
| ADRENAL | OR 0.95 (0.82 to 1.1), hydrocortisone vs placebo | 3.76 (2.39 to 5.9) | 5.68 | no | no | no | no | 3.96 (2.46–6.36) | 2.46 | – |
| HYDRAREA | RD (percentage points) -1.8 (-12.3 to 8.9), saline vs bicarbonate (as reported: saline 33.3%, bicarbonate 35.1%) | – | – | no | no | no | no | – | – | the run reached no estimate (status signed_off) |
| BICAR-ICU | RD (percentage points) -5.5 (-15.2 to 4.2), bicarbonate vs control | – | – | no | no | no | no | – | – | the run reached no estimate (status signed_off) |
| CAPE COD | RD (percentage points) -5.6 (-9.6 to -1.7), hydrocortisone vs placebo | 8.78 (-1.86 to 19.4) | 2.48 | no | no | no | no | – | 21.29 | – |
| STARRT-AKI | RR 1 (0.93 to 1.09), accelerated vs standard RRT initiation | 1.66 (0.25 to 11) | 0.52 | yes | no | yes | yes | 1.66 (0.25–11.04) | 44.11 | – |
| EvK | RD in survival (percentage points) -7.8 (-13 to -2.4), etomidate vs ketamine | 4.33 (-4.72 to 13.4) | 2.27 | no | no | no | no | – | 18.10 | the trial's RD is in survival: compared with −RD of the event risk |
| ECLS-SHOCK | RR 0.98 (0.8 to 1.19), ECLS vs usual care | – | – | no | no | no | no | – | – | S8 not met at the first gate: the trial leaves the agreement set, and the set is recomputed by the outcome-blind rule (SCORING.md item 9) |
| LOVIT | RR 1.21 (1.04 to 1.4), vitamin C vs placebo | – | – | no | no | no | no | – | – | the run reached no estimate (status signed_off) |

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

Run `runs/mimic-secondary`. Each set is reported on its own and never pooled. A trial that did not reach an estimate counts as no agreement on every binary metric.

### Core set (primary agreement set)

**Standardized difference agreement:** 0/10 (0%), exact 95% CI 0–31%
**Pooled ratio of ratios** (3 ratio-measure trials, random effects, REML): 1.88 (0.56–6.35), τ² 1.059

Secondary: estimate agreement 0/10 (0%), regulatory 0/10 (0%), direction 1/10 (10%). Failures 5; orientation awaiting confirmation 0 (not in the denominator); left the set by S8 2 (the set must be recomputed).

| Trial | Trial result | Emulation | z | Std. diff | Estimate | Regulatory | Direction | ROR | CI width | Notes |
|---|---|---|---|---|---|---|---|---|---|---|
| ACURASYS | HR (adjusted for PaO2:FiO2, plateau pressure, SAPS II) 0.68 (0.48 to 0.98), cisatracurium vs placebo | – | – | no | no | no | no | – | – | no signed-off report (status stopped: stopped at the concepts review by SKD (Samrat Kumar Dey): No concept for PaO2/FiO2 and it cannot be computed; PaO2 or FiO2 alone is a different event; fails per RB-C3 answered as RB-C2) |
| CRISTAL | RR 0.96 (0.88 to 1.04), colloids vs crystalloids | 0.737 (0.69 to 0.787) | -4.87 | no | no | no | yes | 0.77 (0.69–0.85) | 1.14 | SCORING item 37 settings (S-W 500 resamples, S-MI 200 per imputation) |
| APROCCHSS | RR 0.88 (0.78 to 0.99), hydrocortisone + fludrocortisone vs placebo | – | – | no | no | no | no | – | – | S8 not met at the first gate: the trial leaves the agreement set, and the set is recomputed by the outcome-blind rule (SCORING.md item 9) |
| CHEST | RR 1.06 (0.96 to 1.18), hydroxyethyl starch vs saline | – | – | no | no | no | no | – | – | no signed-off report (status blocked) |
| ADRENAL | OR 0.95 (0.82 to 1.1), hydrocortisone vs placebo | 6.76 (2.42 to 18.9) | 3.70 | no | no | no | no | 7.12 (2.52–20.12) | 7.82 | SCORING item 37 settings (S-W 500 resamples, S-MI 200 per imputation) |
| HYDRAREA | RD (percentage points) -1.8 (-12.3 to 8.9), saline vs bicarbonate (as reported: saline 33.3%, bicarbonate 35.1%) | – | – | no | no | no | no | – | – | the run reached no estimate (status signed_off) |
| BICAR-ICU | RD (percentage points) -5.5 (-15.2 to 4.2), bicarbonate vs control | – | – | no | no | no | no | – | – | the run reached no estimate (status signed_off) |
| CAPE COD | RD (percentage points) -5.6 (-9.6 to -1.7), hydrocortisone vs placebo | 10.8 (1.74 to 19.8) | 3.26 | no | no | no | no | – | 18.04 | SCORING item 37 settings (S-W 500 resamples, S-MI 200 per imputation) |
| STARRT-AKI | RR 1 (0.93 to 1.09), accelerated vs standard RRT initiation | 1.6 (1.07 to 2.37) | 2.26 | no | no | no | no | 1.60 (1.06–2.39) | 2.21 | SCORING item 37 settings (S-W 500 resamples, S-MI 200 per imputation) |
| EvK | RD in survival (percentage points) -7.8 (-13 to -2.4), etomidate vs ketamine | 7.39 (-3.19 to 18) | 2.52 | no | no | no | no | – | 21.15 | SCORING item 37 settings (S-W 500 resamples, S-MI 200 per imputation); the trial's RD is in survival: compared with −RD of the event risk |
| ECLS-SHOCK | RR 0.98 (0.8 to 1.19), ECLS vs usual care | – | – | no | no | no | no | – | – | S8 not met at the first gate: the trial leaves the agreement set, and the set is recomputed by the outcome-blind rule (SCORING.md item 9) |
| LOVIT | RR 1.21 (1.04 to 1.4), vitamin C vs placebo | – | – | no | no | no | no | – | – | the run reached no estimate (status signed_off) |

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

Run `runs/mimic-secondary`. Each set is reported on its own and never pooled. A trial that did not reach an estimate counts as no agreement on every binary metric.

### Core set (primary agreement set)

**Standardized difference agreement:** 0/10 (0%), exact 95% CI 0–31%
**Pooled ratio of ratios** (3 ratio-measure trials, random effects, REML): 1.89 (0.60–5.98), τ² 1.006

Secondary: estimate agreement 0/10 (0%), regulatory 0/10 (0%), direction 1/10 (10%). Failures 5; orientation awaiting confirmation 0 (not in the denominator); left the set by S8 2 (the set must be recomputed).

| Trial | Trial result | Emulation | z | Std. diff | Estimate | Regulatory | Direction | ROR | CI width | Notes |
|---|---|---|---|---|---|---|---|---|---|---|
| ACURASYS | HR (adjusted for PaO2:FiO2, plateau pressure, SAPS II) 0.68 (0.48 to 0.98), cisatracurium vs placebo | – | – | no | no | no | no | – | – | no signed-off report (status stopped: stopped at the concepts review by SKD (Samrat Kumar Dey): No concept for PaO2/FiO2 and it cannot be computed; PaO2 or FiO2 alone is a different event; fails per RB-C3 answered as RB-C2) |
| CRISTAL | RR 0.96 (0.88 to 1.04), colloids vs crystalloids | 0.735 (0.688 to 0.785) | -4.93 | no | no | no | yes | 0.77 (0.69–0.85) | 1.14 | SCORING item 37 settings (S-W 500 resamples, S-MI 200 per imputation) |
| APROCCHSS | RR 0.88 (0.78 to 0.99), hydrocortisone + fludrocortisone vs placebo | – | – | no | no | no | no | – | – | S8 not met at the first gate: the trial leaves the agreement set, and the set is recomputed by the outcome-blind rule (SCORING.md item 9) |
| CHEST | RR 1.06 (0.96 to 1.18), hydroxyethyl starch vs saline | – | – | no | no | no | no | – | – | no signed-off report (status blocked) |
| ADRENAL | OR 0.95 (0.82 to 1.1), hydrocortisone vs placebo | 5.37 (3.91 to 7.36) | 9.75 | no | no | no | no | 5.65 (3.99–8.00) | 1.88 | SCORING item 37 settings (S-W 500 resamples, S-MI 200 per imputation) |
| HYDRAREA | RD (percentage points) -1.8 (-12.3 to 8.9), saline vs bicarbonate (as reported: saline 33.3%, bicarbonate 35.1%) | – | – | no | no | no | no | – | – | the run reached no estimate (status signed_off) |
| BICAR-ICU | RD (percentage points) -5.5 (-15.2 to 4.2), bicarbonate vs control | – | – | no | no | no | no | – | – | the run reached no estimate (status signed_off) |
| CAPE COD | RD (percentage points) -5.6 (-9.6 to -1.7), hydrocortisone vs placebo | 11 (2.39 to 19.7) | 3.43 | no | no | no | no | – | 17.31 | SCORING item 37 settings (S-W 500 resamples, S-MI 200 per imputation) |
| STARRT-AKI | RR 1 (0.93 to 1.09), accelerated vs standard RRT initiation | 1.61 (1.09 to 2.37) | 2.35 | no | no | no | no | 1.61 (1.08–2.39) | 2.18 | SCORING item 37 settings (S-W 500 resamples, S-MI 200 per imputation) |
| EvK | RD in survival (percentage points) -7.8 (-13 to -2.4), etomidate vs ketamine | 5.01 (-4.66 to 14.7) | 2.28 | no | no | no | no | – | 19.32 | SCORING item 37 settings (S-W 500 resamples, S-MI 200 per imputation); the trial's RD is in survival: compared with −RD of the event risk |
| ECLS-SHOCK | RR 0.98 (0.8 to 1.19), ECLS vs usual care | – | – | no | no | no | no | – | – | S8 not met at the first gate: the trial leaves the agreement set, and the set is recomputed by the outcome-blind rule (SCORING.md item 9) |
| LOVIT | RR 1.21 (1.04 to 1.4), vitamin C vs placebo | – | – | no | no | no | no | – | – | the run reached no estimate (status signed_off) |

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

Run `runs/mimic-secondary`. Each set is reported on its own and never pooled. A trial that did not reach an estimate counts as no agreement on every binary metric.

### Core set (primary agreement set)

**Standardized difference agreement:** 0/10 (0%), exact 95% CI 0–31%
**Pooled ratio of ratios** (3 ratio-measure trials, random effects, REML): 1.57 (0.63–3.95), τ² 0.642

Secondary: estimate agreement 0/10 (0%), regulatory 0/10 (0%), direction 1/10 (10%). Failures 5; orientation awaiting confirmation 0 (not in the denominator); left the set by S8 2 (the set must be recomputed).

| Trial | Trial result | Emulation | z | Std. diff | Estimate | Regulatory | Direction | ROR | CI width | Notes |
|---|---|---|---|---|---|---|---|---|---|---|
| ACURASYS | HR (adjusted for PaO2:FiO2, plateau pressure, SAPS II) 0.68 (0.48 to 0.98), cisatracurium vs placebo | – | – | no | no | no | no | – | – | no signed-off report (status stopped: stopped at the concepts review by SKD (Samrat Kumar Dey): No concept for PaO2/FiO2 and it cannot be computed; PaO2 or FiO2 alone is a different event; fails per RB-C3 answered as RB-C2) |
| CRISTAL | RR 0.96 (0.88 to 1.04), colloids vs crystalloids | 0.696 (0.652 to 0.742) | -6.00 | no | no | no | yes | 0.72 (0.65–0.81) | 1.14 | SCORING item 37 settings (S-W 500 resamples, S-MI 200 per imputation) |
| APROCCHSS | RR 0.88 (0.78 to 0.99), hydrocortisone + fludrocortisone vs placebo | – | – | no | no | no | no | – | – | S8 not met at the first gate: the trial leaves the agreement set, and the set is recomputed by the outcome-blind rule (SCORING.md item 9) |
| CHEST | RR 1.06 (0.96 to 1.18), hydroxyethyl starch vs saline | – | – | no | no | no | no | – | – | no signed-off report (status blocked) |
| ADRENAL | OR 0.95 (0.82 to 1.1), hydrocortisone vs placebo | 3.44 (2.63 to 4.5) | 8.26 | no | no | no | no | 3.62 (2.67–4.92) | 1.71 | SCORING item 37 settings (S-W 500 resamples, S-MI 200 per imputation) |
| HYDRAREA | RD (percentage points) -1.8 (-12.3 to 8.9), saline vs bicarbonate (as reported: saline 33.3%, bicarbonate 35.1%) | – | – | no | no | no | no | – | – | the run reached no estimate (status signed_off) |
| BICAR-ICU | RD (percentage points) -5.5 (-15.2 to 4.2), bicarbonate vs control | – | – | no | no | no | no | – | – | the run reached no estimate (status signed_off) |
| CAPE COD | RD (percentage points) -5.6 (-9.6 to -1.7), hydrocortisone vs placebo | 14 (6.16 to 21.8) | 4.38 | no | no | no | no | – | 15.66 | SCORING item 37 settings (S-W 500 resamples, S-MI 200 per imputation) |
| STARRT-AKI | RR 1 (0.93 to 1.09), accelerated vs standard RRT initiation | 1.52 (1.05 to 2.18) | 2.20 | no | no | no | no | 1.52 (1.05–2.20) | 2.07 | SCORING item 37 settings (S-W 500 resamples, S-MI 200 per imputation) |
| EvK | RD in survival (percentage points) -7.8 (-13 to -2.4), etomidate vs ketamine | 4.39 (-4.86 to 13.6) | 2.24 | no | no | no | no | – | 18.49 | SCORING item 37 settings (S-W 500 resamples, S-MI 200 per imputation); the trial's RD is in survival: compared with −RD of the event risk |
| ECLS-SHOCK | RR 0.98 (0.8 to 1.19), ECLS vs usual care | – | – | no | no | no | no | – | – | S8 not met at the first gate: the trial leaves the agreement set, and the set is recomputed by the outcome-blind rule (SCORING.md item 9) |
| LOVIT | RR 1.21 (1.04 to 1.4), vitamin C vs placebo | – | – | no | no | no | no | – | – | the run reached no estimate (status signed_off) |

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

Run `runs/mimic-secondary`. Each set is reported on its own and never pooled. A trial that did not reach an estimate counts as no agreement on every binary metric.

### Core set (primary agreement set)

**Standardized difference agreement:** 1/10 (10%), exact 95% CI 0–45%
**Pooled ratio of ratios** (2 ratio-measure trials, random effects, REML): 1.39 (0.61–3.18), τ² 0.342

Secondary: estimate agreement 1/10 (10%), regulatory 0/10 (0%), direction 1/10 (10%). Failures 6; orientation awaiting confirmation 0 (not in the denominator); left the set by S8 2 (the set must be recomputed).

| Trial | Trial result | Emulation | z | Std. diff | Estimate | Regulatory | Direction | ROR | CI width | Notes |
|---|---|---|---|---|---|---|---|---|---|---|
| ACURASYS | HR (adjusted for PaO2:FiO2, plateau pressure, SAPS II) 0.68 (0.48 to 0.98), cisatracurium vs placebo | – | – | no | no | no | no | – | – | no signed-off report (status stopped: stopped at the concepts review by SKD (Samrat Kumar Dey): No concept for PaO2/FiO2 and it cannot be computed; PaO2 or FiO2 alone is a different event; fails per RB-C3 answered as RB-C2) |
| CRISTAL | RR 0.96 (0.88 to 1.04), colloids vs crystalloids | 0.888 (0.841 to 0.936) | -1.55 | yes | yes | no | yes | 0.92 (0.84–1.02) | 1.11 | SCORING item 37 settings (S-W 500 resamples, S-MI 200 per imputation) |
| APROCCHSS | RR 0.88 (0.78 to 0.99), hydrocortisone + fludrocortisone vs placebo | – | – | no | no | no | no | – | – | S8 not met at the first gate: the trial leaves the agreement set, and the set is recomputed by the outcome-blind rule (SCORING.md item 9) |
| CHEST | RR 1.06 (0.96 to 1.18), hydroxyethyl starch vs saline | – | – | no | no | no | no | – | – | no signed-off report (status blocked) |
| ADRENAL | OR 0.95 (0.82 to 1.1), hydrocortisone vs placebo | – | – | no | no | no | no | – | – | S-MI not computed: delta contains nan value(s). Convergence halted. Please see the following tips in the lifelines documentation: https://lifelines.readthedocs.io/en/latest/Examples.html#problems-with-convergence-in-the-cox-proportional-hazard-model |
| HYDRAREA | RD (percentage points) -1.8 (-12.3 to 8.9), saline vs bicarbonate (as reported: saline 33.3%, bicarbonate 35.1%) | – | – | no | no | no | no | – | – | the run reached no estimate (status signed_off) |
| BICAR-ICU | RD (percentage points) -5.5 (-15.2 to 4.2), bicarbonate vs control | – | – | no | no | no | no | – | – | the run reached no estimate (status signed_off) |
| CAPE COD | RD (percentage points) -5.6 (-9.6 to -1.7), hydrocortisone vs placebo | 3.94 (-2.26 to 10.2) | 2.54 | no | no | no | no | – | 12.41 | SCORING item 37 settings (S-W 500 resamples, S-MI 200 per imputation) |
| STARRT-AKI | RR 1 (0.93 to 1.09), accelerated vs standard RRT initiation | 2.15 (1.6 to 2.88) | 4.95 | no | no | no | no | 2.15 (1.59–2.91) | 1.79 | SCORING item 37 settings (S-W 500 resamples, S-MI 200 per imputation) |
| EvK | RD in survival (percentage points) -7.8 (-13 to -2.4), etomidate vs ketamine | 4.33 (-4.72 to 13.4) | 2.27 | no | no | no | no | – | 18.10 | SCORING item 37 settings (S-W 500 resamples, S-MI 200 per imputation); the trial's RD is in survival: compared with −RD of the event risk |
| ECLS-SHOCK | RR 0.98 (0.8 to 1.19), ECLS vs usual care | – | – | no | no | no | no | – | – | S8 not met at the first gate: the trial leaves the agreement set, and the set is recomputed by the outcome-blind rule (SCORING.md item 9) |
| LOVIT | RR 1.21 (1.04 to 1.4), vitamin C vs placebo | – | – | no | no | no | no | – | – | the run reached no estimate (status signed_off) |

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
