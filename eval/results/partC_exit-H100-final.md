# Part C: drafted TTE elements against the gold (exit-H100-final, replicate 1)

SCORING part C and item 45. Gold: two annotators, LLM first-pass adjudication with an investigator check (item 42). Time zero is rated, not scored automatically (existing rows in eval/gold/time_zero_rating.xlsx).

## Correct per element (of 10 trials)

| Element | qwen3:32b | medgemma:27b | gpt-oss:20b | gpt-oss:20b low | Fleiss κ (3 models) |
|---|---|---|---|---|---|
| eligibility | 0/10 (partly 1, wrong 9) | 0/10 (partly 1, wrong 9) | 0/10 (partly 1, wrong 9) | 0/10 (partly 1, wrong 9) | 1.00 |
| eligibility relaxed | 0/10 (partly 2, wrong 8) | 0/10 (partly 3, wrong 7) | 0/10 (partly 2, wrong 8) | 0/10 (partly 2, wrong 8) | 0.44 |
| treatment strategies | 0/10 (partly 7, wrong 3) | 0/10 (partly 7, wrong 3) | 0/10 (partly 7, wrong 3) | 0/10 (partly 7, wrong 3) | 1.00 |
| follow up | 6/10 (wrong 4) | 6/10 (wrong 4) | 6/10 (wrong 4) | 6/10 (wrong 4) | 1.00 |
| outcomes | 6/10 (partly 4) | 6/10 (partly 4) | 6/10 (partly 4) | 6/10 (partly 4) | 1.00 |
| causal contrast | 10/10 () | 10/10 () | 10/10 () | 10/10 () | – |
| assignment | 10/10 () | 10/10 () | 10/10 () | 10/10 () | – |
| analysis plan | 10/10 () | 10/10 () | 10/10 () | 10/10 () | – |
| time zero | 8/10 (wrong 2) | 5/10 (wrong 5) | 9/10 (wrong 1) | 8/10 (wrong 2) | 0.15 |

## Per trial (qwen3:32b)

| Trial | eligibility | eligibility relaxed | treatment strategies | follow up | outcomes | causal contrast | assignment | analysis plan | time zero |
|---|---|---|---|---|---|---|---|---|---|
| NCT00475852 | wrong: 0/7 criteria right | wrong: 2/7 criteria right | partly: 001 nesiritide: dose; 001 nesiritide: frequency; 001: extra Nesiritide; 002 placebo: dose | correct | correct | correct | correct | correct | correct: acceptable alternative |
| NCT00953303 | wrong: 1/9 criteria right | wrong: 3/9 criteria right | partly: glucocorticoid dexamethasone: dose; glucocorticoid dexamethasone: frequency; glucocorticoid prednisone: dose; glucocorticoid prednisone: frequency | correct | correct | correct | correct | correct | wrong: different |
| NCT01223690 | wrong: 0/6 criteria right | wrong: 2/6 criteria right | wrong: comparator flag differs | correct | correct | correct | correct | correct | correct: acceptable alternative |
| NCT01560650 | wrong: 2/5 criteria right | wrong: 2/5 criteria right | wrong: comparator flag differs | correct | correct | correct | correct | correct | correct: acceptable alternative |
| NCT02856698 | wrong: 0/4 criteria right | wrong: 0/4 criteria right | partly: midazolam midazolam: dose; midazolam midazolam: frequency; morphine morphine: dose; morphine morphine: frequency | wrong: end event; end rule | partly: end event | correct | correct | correct | correct: same |
| NCT03258684 | partly: 2/4 criteria right | partly: 2/4 criteria right | wrong: comparator flag differs | wrong: end event; end rule | partly: end event | correct | correct | correct | correct: acceptable alternative |
| NCT03592693 | wrong: 1/10 criteria right | wrong: 3/10 criteria right | partly: Vitamin-Steroid hydrocortisone: dose; Vitamin-Steroid hydrocortisone: frequency; Vitamin-Steroid hydrocortisone: duration; Vitamin-Steroid: extra Hydrocortisone | wrong: end event; end rule | partly: end event | correct | correct | correct | wrong: different |
| Lyu et al. | wrong: 2/11 criteria right | wrong: 3/11 criteria right | partly: Vitamin C,thiamine,hydrocortisone vitamin C: dose; Vitamin C,thiamine,hydrocortisone thiamine: dose; Vitamin C,thiamine,hydrocortisone hydrocortisone: dose; Vitamin C,thiamine,hydrocortisone hydrocortisone: frequency | correct | correct | correct | correct | correct | correct: acceptable alternative |
| NCT04134403 | wrong: 5/12 criteria right | partly: 6/12 criteria right | partly: Arm 1: Intervention: usual care not found; Arm 1: Intervention: hydrocortisone not found; Arm 1: Intervention thiamine: dose; Arm 1: Intervention thiamine: frequency | correct | correct | correct | correct | correct | correct: acceptable alternative |
| NCT06091982 | wrong: 0/5 criteria right | wrong: 1/5 criteria right | partly: AKI-RRT: renal replacement therapy not found; AKI-RRT: extra intermittent hemodialysis; AKI-RRT: extra continuous veno-venous hemofiltration; AKI-RRT: extra continuous veno-venous hemodialysis | wrong: end event; end rule | partly: end event | correct | correct | correct | correct: acceptable alternative |
