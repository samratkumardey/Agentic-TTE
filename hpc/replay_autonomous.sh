#!/bin/bash
# The autonomous arm of the Phase 3 MIMIC Replay (eval/SCORING.md items 33-36): the 12 core
# trials, each run end to end with no person, under the frozen rules and policy. Run from the
# repository root after `source hpc/env.sh`, in a GPU session (Open OnDemand), inside tmux:
#
#   bash hpc/replay_autonomous.sh              # every core trial without a finished run
#   bash hpc/replay_autonomous.sh NCT02643381  # one trial
#   bash hpc/replay_autonomous.sh status       # each trial's status and stop reason
#
# Each trial: runs/<label>/<NCT>/ (label $ATTE_REPLAY_LABEL, default mimic-autonomous-2,
# item 36: the first batch, blocked at the gate, is kept in runs/mimic-autonomous/) with
# report.md, result.json (for the Concordance agent), run.json, checkpoints.sqlite (aggregates,
# no patient rows) and manifest.txt. A few MB per trial; under 200 MB for all 12.
#
# Settings (recorded in run.json and manifest.txt; none may change once a trial has run):
#   --repair --autonomy --balance-advice --auto eval/policies/autonomous-v1.json (item 34/35)
#   item 31: the qwen3:32b core draft, the Clinician v4 sheet, $ATTE_CDM, 500 bootstrap
#            resamples, S8 at the gate, data classification deidentified, approved
# The balance advice can call the model, so every trial starts a fresh Ollama with the scored
# settings (OLLAMA_NUM_PARALLEL=1) and its own LLM cache, and the session needs a whole GPU.
# A trial is never rerun once it has a result: a run that stopped or failed counts (item 33).
#
# Pipeline v2 (SCORING item 39): ATTE_PIPELINE=v2 adds --pipeline v2 (data-v3, compiler-v2
# with the severity set, statistician-v2's S-MI primary); the label defaults to
# mimic-autonomous-v2-dev (step 3, the core development run). Refused until item 39 is
# confirmed. v1 runs are unchanged.
#   ATTE_PIPELINE=v2 bash hpc/replay_autonomous.sh
#
# The held-out breadth test (SCORING item 39, step 6): ATTE_SET=breadth runs the 10 breadth
# trials (hpc/trial_set.sh) with the same settings, from the breadth drafts and Clinician v4
# sheets (defaults runs/exit-A100-breadth/... and runs/exit-A100-breadth-clinician-v4/...;
# ATTE_DRAFTS and ATTE_CLINICIAN_SHEETS override), into runs/mimic-breadth-v1/ or
# runs/mimic-breadth-v2/. Refused unless v2 is frozen (tag pipeline-v2-frozen) with the pipeline
# code unchanged since, and item 40's labels are committed and complete. Run both versions;
# open no report until both have finished and the orientations are confirmed (item 30):
#   ATTE_SET=breadth ATTE_PIPELINE=v1 bash hpc/replay_autonomous.sh
#   ATTE_SET=breadth ATTE_PIPELINE=v2 bash hpc/replay_autonomous.sh
#
# The crash fixes (SCORING item 41): ATTE_PIPELINE=v1.1 or v2.1 is v1's or v2's rules with the
# three fixes, breadth set only, frozen at tag pipeline-v2.1-frozen (refused before item 41 is
# confirmed and the tag exists), into runs/mimic-breadth-v1.1/ or runs/mimic-breadth-v2.1/:
#   ATTE_SET=breadth ATTE_PIPELINE=v1.1 bash hpc/replay_autonomous.sh
#   ATTE_SET=breadth ATTE_PIPELINE=v2.1 bash hpc/replay_autonomous.sh
set -uo pipefail
[[ -n "${ATTE_PROJECT_DIR:-}" ]] || { echo "[atte] source hpc/env.sh first"; exit 1; }
# shellcheck source=/dev/null
source hpc/exit_run_common.sh

PIPELINE="${ATTE_PIPELINE:-v1}"
SET="${ATTE_SET:-core}"
case "$PIPELINE" in v1|v2|v1.1|v2.1) ;; *) echo "[atte] ATTE_PIPELINE is v1, v2, v1.1 or v2.1, not $PIPELINE"; exit 2 ;; esac
RULES="${PIPELINE%.1}"  # the rules (--pipeline): v1.1 and v2.1 are v1 and v2 with item 41's fixes
TAG=pipeline-v2-frozen; [[ "$PIPELINE" == *.1 ]] && TAG=pipeline-v2.1-frozen
[[ "$PIPELINE" == *.1 && "$SET" != breadth ]] && { echo "[atte] $PIPELINE runs on the breadth set only (item 41)"; exit 2; }
case "$SET" in
  core)
    if [[ "$PIPELINE" == v1 ]]; then LABEL="${ATTE_REPLAY_LABEL:-mimic-autonomous-2}"
    else LABEL="${ATTE_REPLAY_LABEL:-mimic-autonomous-v2-dev}"; fi
    DRAFTS="${ATTE_DRAFTS:-runs/exit-H100-core/qwen3_32b/rep1}"
    SHEETS="${ATTE_CLINICIAN_SHEETS:-runs/exit-A100-core-clinician-v4/qwen3_32b/rep1}" ;;
  breadth)
    LABEL="${ATTE_REPLAY_LABEL:-mimic-breadth-$PIPELINE}"
    DRAFTS="${ATTE_DRAFTS:-runs/exit-A100-breadth/qwen3_32b/rep1}"
    SHEETS="${ATTE_CLINICIAN_SHEETS:-runs/exit-A100-breadth-clinician-v4/qwen3_32b/rep1}" ;;
  *) echo "[atte] ATTE_SET is core or breadth, not $SET"; exit 2 ;;
esac
CDM="${ATTE_CDM:-${ATTE_OMOP_DIR:-}/mimiciv-3.1-cdm54-19365483.duckdb}"
POLICY="eval/policies/autonomous-v1.json"
# shellcheck source=/dev/null
source hpc/trial_set.sh
CORE="$(atte_trial_set "$SET")" || exit 1  # the trials of this set (core or breadth)

status_of() {  # status and stop reason of a finished run
  uv run python -c 'import json,sys; d = json.load(open(sys.argv[1])); print(d["status"], "|", d.get("stop_reason") or "-", "|", "analysed" if d.get("analysis") else "no analysis")' "$1"
}

if [[ "${1:-}" == status ]]; then
  for t in $CORE; do
    d="runs/$LABEL/$t"
    if [[ -f "$d/result.json" ]]; then echo "$t  $(status_of "$d/result.json")"
    elif [[ -d "$d" ]]; then echo "$t  started, no result (see $d/steps.log)"
    else echo "$t  not started"; fi
  done
  exit 0
fi

# The rules must be confirmed before any trial runs (items 34 to 36).
ITEMS="34 35 36"; [[ "$RULES" == v2 ]] && ITEMS="34 35 36 39"
[[ "$PIPELINE" == *.1 ]] && ITEMS="$ITEMS 41"
for item in $ITEMS; do
  grep -qE "^  $item\. .*confirmed by the user on" eval/SCORING.md || {
    echo "[atte] SCORING.md item $item is not confirmed: no autonomous run before it is"; exit 1; }
done
if ! git diff --quiet || ! git diff --cached --quiet; then
  echo "[atte] uncommitted changes in the checkout; run 'git status' and 'git pull' first"; exit 1
fi
if [[ "$SET" == breadth ]]; then  # item 39 step 6 (item 41 for v1.1, v2.1): frozen code, labels
  git rev-parse -q --verify "refs/tags/$TAG" > /dev/null || {
    echo "[atte] no tag $TAG: run 'git fetch --tags'; no breadth run before the freeze"; exit 1; }
  git diff --quiet "$TAG" HEAD -- agentic_tte || {
    echo "[atte] the pipeline code changed since $TAG: a breadth run needs the frozen code"; exit 1; }
  uv run python eval/emulability.py check > /dev/null || {
    echo "[atte] item 40's labels are missing or incomplete (eval/emulability.py check)"; exit 1; }
fi
[[ -f "$CDM" ]] || { echo "[atte] no CDM at $CDM (set ATTE_CDM)"; exit 1; }
# One GPU per model, as in every earlier run: a two-GPU session uses its first (item 36).
export CUDA_VISIBLE_DEVICES="${CUDA_VISIBLE_DEVICES%%,*}"
exit_refuse_mig || exit 1
[[ -n "$(exit_gpu_query --query-gpu=name --format=csv,noheader 2>/dev/null)" ]] || {
  echo "[atte] the balance advice may call the model: run this in a GPU session"; exit 1; }

TRIALS="${1:-$CORE}"
for t in $TRIALS; do
  [[ " $CORE " == *" $t "* ]] || { echo "[atte] $t is not a $SET trial: $CORE"; exit 2; }
done

for t in $TRIALS; do
  OUT="runs/$LABEL/$t"
  if [[ -e "$OUT" ]]; then
    echo "[atte] $t: $OUT exists, not run again ($( [[ -f "$OUT/result.json" ]] && status_of "$OUT/result.json" || echo 'no result: move it aside, with its reason, to restart'))"
    continue
  fi
  [[ -f "$DRAFTS/$t.protocol.json" ]] || { echo "[atte] $t: no draft $DRAFTS/$t.protocol.json"; continue; }
  [[ -f "$SHEETS/$t.clinician.json" ]] || { echo "[atte] $t: no sheet $SHEETS/$t.clinician.json"; continue; }
  mkdir -p "$OUT"
  # A fresh server and cache per trial, so no answer depends on another trial's requests.
  # shellcheck source=/dev/null
  source hpc/interactive_ollama.sh stop > /dev/null
  # shellcheck source=/dev/null
  source hpc/interactive_ollama.sh || exit 1
  export ATTE_CACHE_DIR="$ATTE_PROJECT_DIR/replay/$LABEL/$t"  # after interactive_ollama.sh
  mkdir -p "$ATTE_CACHE_DIR"
  {
    echo "--- autonomous run $(date -Is)"
    echo "job_id=${SLURM_JOB_ID:-interactive}"
    echo "node=$(hostname -s)"
    echo "git_commit=$(git rev-parse --short HEAD)"
    echo "cdm=$CDM"
    echo "draft=$DRAFTS/$t.protocol.json"
    echo "clinician_sheet=$SHEETS/$t.clinician.json"
    echo "policy=$POLICY sha256=$(sha256sum "$POLICY" | cut -c1-16)"
    echo "flags=--repair --autonomy --balance-advice --s8 --bootstrap 500 --pipeline $RULES"
    echo "pipeline=$PIPELINE"
    echo "trial_set=$SET"
    [[ "$SET" == breadth ]] && echo "frozen=$TAG $(git rev-parse --short "$TAG^{commit}")"
    echo "gpu=$(exit_gpu_query --query-gpu=name,memory.total --format=csv,noheader)"
    echo "cuda_visible_devices=${CUDA_VISIBLE_DEVICES:-}"
    echo "ollama_version=$(curl -sf "$ATTE_OLLAMA_HOST/api/version")"
    echo "ollama_num_parallel=$OLLAMA_NUM_PARALLEL"
    echo "model=$ATTE_MODEL think=$ATTE_THINK"
    echo "llm_cache=$ATTE_CACHE_DIR"
  } >> "$OUT/manifest.txt"
  echo "[atte] $t: autonomous run in $OUT"
  uv run agentic-tte replay start --out "$OUT" --db "$CDM" --protocol "$DRAFTS/$t.protocol.json" \
    --clinician-sheet "$SHEETS/$t.clinician.json" --classification deidentified --approved \
    --bootstrap 500 --s8 --repair --autonomy --balance-advice --auto "$POLICY" \
    --pipeline "$RULES" \
    2>&1 | tee -a "$OUT/steps.log"
  rc=${PIPESTATUS[0]}
  echo "finished=$(date -Is) exit=$rc" >> "$OUT/manifest.txt"
  if [[ -f "$OUT/result.json" ]]; then
    echo "[atte] $t: $(status_of "$OUT/result.json")"
  else
    echo "[atte] $t: no result (exit $rc): a failure of the autonomous arm; see $OUT/steps.log"
  fi
done
# shellcheck source=/dev/null
source hpc/interactive_ollama.sh stop > /dev/null
echo "[atte] done; summary: bash hpc/replay_autonomous.sh status"
