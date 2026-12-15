# Part B: concept extraction against the gold (exit-H100-final, replicate 1)

Gold: 10 trials, 73 free-text criteria, 123 concepts; two annotators, disagreements adjudicated by an LLM first pass with an investigator check (SCORING items 42, 43). Registry-structured criteria (minimumAge) are listed, not scored. 95% intervals: cluster bootstrap over trials (2000 resamples, seed 20261024).

## Primary endpoint: strict micro-F1

| Arm | Match | Precision | Recall | F1 (95% CI) | Macro F1 | TP / pred / gold |
|---|---|---|---|---|---|---|
| qwen3:32b | strict | 25.5 | 28.5 | 26.9 (19.7–35.0) | 28.1 | 35 / 137 / 123 |
| qwen3:32b | relaxed | 51.8 | 57.7 | 54.6 (43.9–63.4) | 50.6 | 71 / 137 / 123 |
| medgemma:27b | strict | 33.1 | 44.7 | 38.1 (27.4–49.0) | 41.2 | 55 / 166 / 123 |
| medgemma:27b | relaxed | 48.2 | 65.0 | 55.4 (48.8–63.9) | 56.6 | 80 / 166 / 123 |
| gpt-oss:20b | strict | 39.6 | 48.0 | 43.4 (33.6–54.8) | 45.0 | 59 / 149 / 123 |
| gpt-oss:20b | relaxed | 51.0 | 61.8 | 55.9 (45.8–64.8) | 56.6 | 76 / 149 / 123 |
| gpt-oss:20b low | strict | 32.4 | 36.6 | 34.4 (27.2–42.4) | 35.1 | 45 / 139 / 123 |
| gpt-oss:20b low | relaxed | 50.4 | 56.9 | 53.4 (41.2–64.2) | 52.6 | 70 / 139 / 123 |

gpt-oss:20b low is the exploratory arm (amendment 3), never in the comparison.

## Exploratory: lenient names (item 43, added after the exact results were seen)

Names match when equal, when one's words contain the other's (2+ words) or when spelled almost alike (as for the annotators' agreement). Domain, value and time as above. Not the pre-registered endpoint.

| Arm | Match | Precision | Recall | F1 (95% CI) |
|---|---|---|---|---|
| qwen3:32b | strict | 32.1 | 35.8 | 33.8 (24.5–44.2) |
| qwen3:32b | relaxed | 69.3 | 77.2 | 73.1 (66.9–78.7) |
| medgemma:27b | strict | 36.7 | 49.6 | 42.2 (31.1–54.0) |
| medgemma:27b | relaxed | 56.6 | 76.4 | 65.1 (59.3–72.9) |
| gpt-oss:20b | strict | 45.6 | 55.3 | 50.0 (39.2–61.7) |
| gpt-oss:20b | relaxed | 62.4 | 75.6 | 68.4 (59.8–76.9) |
| gpt-oss:20b low | strict | 40.3 | 45.5 | 42.7 (34.7–51.9) |
| gpt-oss:20b low | relaxed | 64.0 | 72.4 | 67.9 (58.8–75.7) |

## F1 differences between the pre-registered models (paired bootstrap, 95% CI)

| Pair | Match | Difference CI |
|---|---|---|
| qwen3_32b vs alibayram_medgemma_27b | relaxed | -12.0 to 7.7 |
| qwen3_32b vs alibayram_medgemma_27b | strict | -19.7 to -2.4 |
| qwen3_32b vs gpt-oss_20b | relaxed | -14.6 to 9.5 |
| qwen3_32b vs gpt-oss_20b | strict | -22.7 to -8.9 |
| alibayram_medgemma_27b vs gpt-oss_20b | relaxed | -5.2 to 5.1 |
| alibayram_medgemma_27b vs gpt-oss_20b | strict | -11.7 to 1.6 |

## Secondary measures

| Arm | Value acc. | Time acc. | Atoms abs. diff | Category acc. | Complexity κ | Spearman ρ (p) | Trial failures |
|---|---|---|---|---|---|---|---|
| qwen3:32b | 74.6 | 73.2 | 0.55 | 100.0 | 0.92 | 0.65 (0.04) | 0 |
| medgemma:27b | 85.0 | 80.0 | 0.84 | 98.6 | 0.70 | 0.63 (0.05) | 0 |
| gpt-oss:20b | 86.8 | 90.8 | 0.37 | 98.6 | 0.78 | 0.55 (0.10) | 0 |
| gpt-oss:20b low | 75.7 | 87.1 | 0.58 | 98.6 | 0.72 | 0.72 (0.02) | 0 |

## Per trial: strict F1

| Trial | qwen3:32b | medgemma:27b | gpt-oss:20b | gpt-oss:20b low |
|---|---|---|---|---|
| NCT00475852 | 7.4 | 34.5 | 28.6 | 23.1 |
| NCT00953303 | 17.8 | 12.0 | 28.6 | 23.3 |
| NCT01223690 | 20.0 | 47.6 | 41.2 | 51.6 |
| NCT01560650 | 43.5 | 57.1 | 66.7 | 38.1 |
| NCT02856698 | 16.7 | 50.0 | 50.0 | 16.7 |
| NCT03258684 | 50.0 | 75.0 | 87.5 | 62.5 |
| NCT03592693 | 16.7 | 27.6 | 29.6 | 22.2 |
| Lyu et al. | 40.0 | 38.5 | 51.9 | 46.2 |
| NCT04134403 | 34.1 | 47.8 | 54.5 | 32.6 |
| NCT06091982 | 35.3 | 22.2 | 11.1 | 35.3 |
