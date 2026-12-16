# Agentic-TTE manuscript: context for a Claude chat

*Upload this file together with `agentic-tte-overleaf.zip` (the full LaTeX project). Written 2026-12-15 from the repository at commit `7008233`.*

---

## 1. What you are helping with

You are helping Samrat Kumar Dey (SKD, University of Missouri) revise a research manuscript:

> **Agentic-TTE: A Data-Gated Multi-Agent Framework for Target Trial Emulation on OMOP Electronic Health Records**

- **Format:** LaTeX, compiled on Overleaf with pdfLaTeX and BibTeX (`unsrtnat`). It runs to about 16,000 words of sections plus a supplement.
- **The author:** not an expert in every field the paper touches. Prefer short, plain answers and plain wording.
- **Your role:**
  - revise wording;
  - check consistency between sections;
  - suggest structure;
  - draft missing statements when the author gives the facts.
- **Do not change any number.** Every number comes from a pre-registered, scored analysis in the code repository. If two numbers conflict, point it out; do not pick one.

## 2. What the paper is about (the framing the author chose)

**Target trial emulation (TTE)** estimates treatment effects from observational health records by mirroring a randomized trial's protocol:
- eligibility;
- treatment strategies;
- assignment;
- time zero;
- follow-up;
- outcomes;
- causal contrast;
- analysis plan.

**Agentic-TTE** is a multi-agent framework that does this automatically from a trial's registry entry, on databases in the OMOP Common Data Model. The test database is MIMIC-IV 3.1: ICU and emergency department patients at one Boston hospital, 2008–2022.

**The central principle:** LLMs are used only where the problem is language. Every step that touches data or produces a number is deterministic, inspectable and versioned.

**The contribution is the framework and why it can be trusted on other trials and data**, not how many replays agreed with their trial. The order of emphasis the author chose:
1. **How the pipeline decides each trial:** emulable, not emulable, stopped at the gate or by deterministic logic, always with a recorded reason.
2. **The reproducible multi-agent architecture.**
3. **Its use for real-world estimates,** which comes last.

**Rules for presenting results:**
- Report **every** trial's outcome and reason (the ledgers in the supplement).
- Agreement with the published RCT is a **benchmark, not truth**. It is read in context and never headlined as "k of n agreed".
- A correct refusal is a success of the gate and audit. A wrong pass or wrong refusal is a limitation, named and explained.
- Development trials (core, 12) and held-out trials (breadth, 10) are always reported apart.

## 3. Architecture (Sections 3–5)

| Part | What it is |
|---|---|
| **Trialist** (LLM) | Drafts the typed protocol from the registry entry: criterion atoms, treatment components, time-zero proposal. Arms, outcomes, follow-up, contrast and age/sex are extracted by deterministic code. |
| **Clinician** (LLM) | Proposes confounders from date-restricted, result-blind PubMed literature; proposes surrogates for unmapped concepts (concept IDs always from the vocabulary, never the model). |
| **Repair agent** | Fixed rules, no LLM, no data (repair-v4). |
| **Informatician** | Vocabulary search and the criteria-to-SQL compiler over OMOP; never looks past time zero for eligibility; reports uncompilable criteria, never drops them. |
| **Protocol Auditor** | Deterministic design checks between compile and gate (10/10 planted faults caught). |
| **Data Support Gate** | Green / amber / red on whether the data can support the trial; amber when an inclusion criterion did not compile. |
| **Statistician** | Clone-censor-weight and other estimators, bootstrap CIs, balance check, sensitivity analyses (multiple imputation, weighting, positivity). |
| **Supervisor** | Rule-based router: every node returns to it, and it records each route with its reason. |
| **Concordance agent** | Computes agreement with the published trial, only after blinding is lifted. |
| **Memory / skills** | A checkpointed protocol state (LangGraph, SQLite) and versioned rule books. |

- **Models:** open-weight, served locally on the university HPC (Ollama on Hellbender). Primary: qwen3:32b. Compared: medgemma:27b, gpt-oss:20b. No patient data ever reach an LLM.
- **Organizing idea:** the framework follows the taxonomy of agentic adaptation (Jiang et al. 2026): the models are frozen, and adaptation happens in tools and skills.

## 4. Names used in the paper

| Paper name | Meaning |
|---|---|
| **B** | Baseline pipeline (v1) |
| **CA** | Confounding-adjusted pipeline (v2, frozen) |
| **B-fix / CA-fix** | v1.1 / v2.1: the same with three crash fixes only (frozen) |
| **Core set** | 12 trials, development set (rules were developed on it; disclosed) |
| **Breadth / held-out set** | 10 trials, held out until the pipeline was frozen |
| **Autonomous arm** | Every review answered automatically and labelled auto-approved; failures count |
| **Rule-book arm** | Reviews answered by a pre-registered rule book; the investigator answered only flagged items |
| **S8** | The rule that nothing before the analysis splits outcomes by arm; trials below its minimum leave the set (`excluded_s8`) |
| **SCORING item N** | A numbered, dated entry in the pre-registration document (`eval/SCORING.md`) |

## 5. Key results (do not change these numbers)

### Verifiable execution (Table `tab:exec`)
- **Trialist drafting:** 80/80 drafts; replicates identical in every configuration.
- **Trialist concepts vs gold (10 trials, 123 concepts), qwen3:32b:**
  - strict F1 27% (95% CI 20–35), the **pre-registered primary**;
  - relaxed F1 55%, and 73% with lenient names (exploratory);
  - gpt-oss:20b strict 43%.
- **Trialist elements vs gold:**
  - contrast, assignment and analysis plan 10/10;
  - follow-up and primary outcome 6/10;
  - arms right but with dose or frequency wording differing, 7/10 (graded *partly correct*, never relabelled correct);
  - time zero same or acceptable 8/10;
  - eligibility 13/73 criteria strict, 24/73 relaxed (exploratory).
- **Clinician confounders:** recall 48%, precision 28%.
- **Compiler vs validated MIMIC-IV definitions:** κ 0.72–1.00. The compiler also reproduced the generator's analysis query exactly.
- **Protocol Auditor:** 10/10 planted faults caught, with no false alarm.
- **Statistician:** planted effects recovered (HR 0.5–3.0; CCW 1.03 for a true 1.00).

### Decisions (pre-registered secondary endpoints, item 40)
- **Held-out set, 8 trials meeting S8:** the clinician labelled 2 emulable and 6 not.
  - Specificity: B 6/6 (CI 54–100%), CA 5/6 (36–100%).
  - One wrong refusal and one wrong pass (BICARICU-2, CA).
- **Core set (development, reported apart):**
  - sensitivity 2/2;
  - specificity 6/9 (autonomous arm) and 5/8 (rule-book arm);
  - three wrong passes in each arm.

### Agreement with published RCTs (R4, the registered primary, read as a benchmark)
- **Core:** 1/11 (autonomous) and 1/10 (rule book), McNemar p = 1. Estimates lean toward harm (pooled ratio of ratios 3.28), which is the pattern of confounding by indication.
- **Held-out:** B 0/8, CA 2/8. After the crash fixes: B-fix 1/8, CA-fix 2/8 (secondary).

### Human and AI-assisted ratings added on 2026-12-15 (exact labels matter)

**Gold annotation**
- Two annotators (κ 0.43 on concept presence and domain).
- An LLM first pass adjudicated their disagreements, and the investigator checked every row.
- **Never call it clinician-adjudicated.**

**Time-zero ratings**
- Two people rated the drafted time zeros: 17/39 agreement, weighted κ 0.20.
- All 22 disagreements were settled by one rule the investigator chose: an eligibility event that starts both arms at the same moment counts as an acceptable alternative.

**Second emulability rater**
- A second clinician rated the 22 trials independently.
- Agreement: 75/88 labels (κ 0.53), 13/22 trial verdicts (κ 0.27). Every disagreement was "not emulable" (rater 1) vs "emulable" (rater 2).
- Scores still use the first clinician's labels, which were frozen before the held-out run.
- The name and role are still pending.

**Audit of the core decisions**
- Two clinicians (H.R., A.Q.) rated 486 decisions **with the help of an AI tool**: a random 20% of core trials in both arms, plus 10 rule-flagged reviews.
- The lower of the two ratings was used per row, a rule fixed beforehand.
- Combined result: 52% appropriate, 36% questionable, 13% wrong, with κ 0.14 (poor agreement).
- **Always describe it as AI-assisted.** The returned workbooks first named the AI tools as raters.

**Cost:** qwen3:32b drafted 10 trials in 22 minutes of GPU time with 101 LLM calls.

## 6. Writing rules for this paper

- **Review labels:** never call auto-approved or rule-decided reviews "clinician review". Say "auto-approved", "rule-guided", or "investigator review" (the author's own decisions).
- **Gold and audit labels:** never call the gold "clinician-adjudicated". Never call the audit a clinician audit without "AI-assisted".
- **Agreement claims:** never claim RCT agreement for a trial without a published numeric result.
- **Primary vs secondary:** keep the strict concept F1 as the primary Trialist measure; relaxed and lenient are exploratory and labelled so. R4 agreement is the registered primary: report it as registered, briefly, and don't call it secondary. Decision accuracy is the pre-registered secondary.
- **Development vs held-out:** always keep them apart.
- **Style:**
  - plain words and short sentences;
  - bullets for lists of results;
  - every figure and table referenced in the text;
  - numbers with their denominators and CIs.
- **Red markers:** `\pending{...}` prints a red "[PENDING: ...]" marker. Don't remove one unless the author gives the missing fact.

**Point to check:** the abstract says agreement with published trials was "kept as a secondary benchmark", while the registered design calls it the primary endpoint (read as a benchmark). Suggest wording that keeps both facts. Don't silently change it.

## 7. What is still pending (all need the author)

1. **Authors:** co-authors, department and full affiliations (`main.tex`, `\pending{co-authors}`).
2. **Second emulability clinician:** name or initials, role, and whether they had seen any pipeline result (`sections/evaluation.tex`, Clinician labels paragraph).
3. **Public repository and archive DOI** (`sections/abstract.tex`, `sections/availability.tex`).
4. **Ethics:** IRB determination for de-identified MIMIC-IV, and the data classification confirmed with the research computing service (`sections/availability.tex`).
5. **CRediT author contributions** and the **competing-interests** statement (`sections/availability.tex`).
6. **Can stay as written:** "data classification confirmed before any EHR data are used" (`sections/applications.tex`); "Second database: planned" (`sections/comparison.tex`), which is the future CREST-2 work on an Oracle Health EHR.
7. **A figure** still to export from draw.io (`sections/tools.tex`, `fig_compile_example`). The PNG exists; the author decides on figures.

## 8. Project files (in the zip)

```
main.tex               preamble, title, author, section order
references.bib         37 references
sections/
  abstract.tex         abstract and code link
  introduction.tex
  background.tex       TTE; agentic AI for clinical research; adaptation of agentic systems
  overview.tex         notation, how each target-trial element is emulated, design principles,
                       place in the adaptation taxonomy, illustrative examples
  agents.tex           Supervisor, Trialist, Clinician, Repair, Concordance
  tools.tex            Informatician (vocabulary, compiler), Protocol Auditor, Data Support Gate,
                       Statistician, memory, rule books and review modes
  comparison.tex       comparison with prior systems (e.g. EmulatRx), autonomy levels, versions
  evaluation.tex       benchmark (includes trials.tex), verifiable execution, holistic utility,
                       every trial, why each failed or reached an estimate, dynamics and
                       reproducibility, cost/safety/alignment, summary
  trials.tex           trial selection (input inside evaluation)
  applications.tex     Replay, Rehearse and Redesign, new OMOP databases
  opportunities.tex    expressiveness, design-level gating, extraction errors, co-adaptation,
                       continual and safe adaptation, efficiency, limitations
  conclusion.tex
  availability.tex     data, code, ethics, contributions, competing interests
  supplement.tex       full per-trial ledgers
figures/               PNG/PDF figures from the analysis scripts; fig1/fig2 are TikZ (.tex);
                       .drawio sources
tables/                generated rows (ledgers, designs, run cost) read with \inputrows
```

**Compiling on Overleaf:** upload the zip as a new project. Set the compiler to pdfLaTeX and the main document to `main.tex`. TikZ figures fall back gracefully if TikZ is missing.
