# Emulability labels: instructions for the clinician rater (SCORING item 40, E-A)

Thank you for rating these trials. For each of 22 randomized trials, the question is:

> **Could this trial's target trial be emulated from what MIMIC-IV records?**

MIMIC-IV (version 3.1) holds the structured records of ICU and hospital stays at Beth Israel Deaconess Medical Center, Boston, 2008 to 2022. The version used here is converted to the OMOP common data model. It includes diagnoses, procedures, medication orders and infusions, laboratory results, charted vital signs and scores, ventilation, admissions, ICU stays, and death (in hospital, and after discharge from state records for up to one year). This OMOP version does not include clinical notes, imaging, infusion rates (only amounts) or urine output.

## What to label

Fill in the Excel workbook `eval/reference/emulability_rating.xlsx` (its Labels sheet has a drop-down for each label; the same instructions are on its first sheet). For each trial, open its registry page (the `registry` link) and the main publication if you need it. Then label four parts:

| Part | Question |
|---|---|
| `treatment` | Is the intervention recorded well enough to know who received it, and when? |
| `comparator` | Is the comparator recorded, or, for placebo or usual care, can "not receiving the treatment" be defined? |
| `primary_outcome` | Is the primary outcome recorded, within its time frame? |
| `population_time_zero` | Can the eligible patients and the moment follow-up starts be identified? |

Write `"emulable"` or `"not_emulable"` in `label`, and one line in `reason` (for example *"recorded as a drug infusion"* or *"this device is not recorded in structured data"*).

- **Judge whether the data can express it, not whether enough patients exist.** Sample size is checked separately.
- **A close substitute counts as not emulable** if the trial's published result would not apply to it. For example, a different drug class, or a different outcome definition.
- If you are unsure, choose the label you think more likely and say so in `reason`.

## What you must not use

Please do not look at anything this project's pipeline produced: its drafted protocols, concept choices, gate results, run reports, counts by arm or estimates. Judge each trial from the registry, the publication, your clinical knowledge and MIMIC-IV's documentation (https://mimic.mit.edu). This keeps your labels independent of the pipeline they are used to score.

## When you are done

Fill in your name, role and the date on the Rater sheet and return the workbook. It is converted with `python eval/emulability.py from-xlsx <workbook>`, which lists anything missing. When nothing is missing, the file is frozen (committed) before the breadth run starts, and it is not changed afterwards.
