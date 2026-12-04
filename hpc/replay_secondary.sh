#!/bin/bash
# The secondary arm of the Phase 3 MIMIC Replay (eval/SCORING.md items 33 and 38): the 12 core
# trials from the same inputs as the autonomous arm, with every review answered by the rule
# book (rulebook-v1). A stage the rules flag pauses for the user. Run from the repository root
# after `source hpc/env.sh`, in a GPU session (Open OnDemand), inside tmux:
#
#   bash hpc/replay_secondary.sh                    # start every core trial not yet started
#   bash hpc/replay_secondary.sh start NCT02643381  # start one trial
#   bash hpc/replay_secondary.sh status             # each trial: result, or the flags it waits on
#   bash hpc/replay_secondary.sh resume NCT02643381 # after answering its flags (see below)
#
# Answering a paused trial (runs/<label>/<NCT>/): read rulebook.md (the flags and why) and the
# stage's files; change only the flagged items with `agentic-tte replay design-answer` or
# `agentic-tte concepts decide` (check concepts with `agentic-tte concepts counts`); write a
# reason for every flag in rulebook.json; then `resume`. Never use counts by arm, outcomes or
# estimates (item 38). No estimate of either arm is opened until every trial here has finished.
# When a rule says the trial fails (RB-C2, RB-C3: no concept for the same event), end the
# paused run instead of resuming it, with reasons in rulebook.json (no GPU needed):
#   uv run agentic-tte replay stop --out runs/<label>/<NCT> --reviewer "<you>" --reason "<why>"
#
# Each trial: runs/<label>/<NCT>/ (label $ATTE_REPLAY_LABEL, default mimic-secondary) with
# report.md, result.json, run.json, checkpoints.sqlite (aggregates, no patient rows), the
# answered flags (rulebook_<stage>_<time>_*.json) and manifest.txt. A few MB per trial.
#
# Settings (recorded in run.json and manifest.txt; the same as the autonomous arm, item 38):
#   --repair --autonomy --balance-advice --rulebook, no --auto
#   item 31: the qwen3:32b core draft, the Clinician v4 sheet, $ATTE_CDM, 500 bootstrap
#            resamples, S8 at the gate, data classification deidentified, approved
# The balance advice can call the model, so every start and resume starts a fresh Ollama with
# the scored settings (OLLAMA_NUM_PARALLEL=1) and the trial's own LLM cache, on one whole GPU.
# A trial is restarted only before its first gate, by hand, with the reason kept (item 32).
set -uo pipefail
[[ -n "${ATTE_PROJECT_DIR:-}" ]] || { echo "[atte] source hpc/env.sh first"; exit 1; }
# shellcheck source=/dev/null
source hpc/exit_run_common.sh

LABEL="${ATTE_REPLAY_LABEL:-mimic-secondary}"
DRAFTS="${ATTE_DRAFTS:-runs/exit-H100-core/qwen3_32b/rep1}"
SHEETS="${ATTE_CLINICIAN_SHEETS:-runs/exit-A100-core-clinician-v4/qwen3_32b/rep1}"
CDM="${ATTE_CDM:-${ATTE_OMOP_DIR:-}/mimiciv-3.1-cdm54-19365483.duckdb}"
CORE="$(uv run python -c "import json; d = json.load(open('eval/reference/replay_selection.json', encoding='utf-8')); print(' '.join(r['nct_id'] for r in d['candidates'] if r.get('core')))")"

status_of() {  # status and stop reason of a finished run
  uv run python -c 'import json,sys; d = json.load(open(sys.argv[1])); print(d["status"], "|", d.get("stop_reason") or "-", "|", "analysed" if d.get("analysis") else "no analysis")' "$1"
}

flags_of() {  # the flags a paused trial waits on
  uv run python -c 'import json,sys; print(", ".join(f["id"] for f in json.load(open(sys.argv[1]))))' "$1"
}

MODE="${1:-start}"
if [[ "$MODE" == status ]]; then
  for t in $CORE; do
    d="runs/$LABEL/$t"
    if [[ -f "$d/result.json" ]]; then echo "$t  $(status_of "$d/result.json")"
    elif [[ -f "$d/pending.txt" ]]; then
      echo "$t  waiting: $(cat "$d/pending.txt") review; flags: $( [[ -f "$d/rulebook_flags.json" ]] && flags_of "$d/rulebook_flags.json" || echo none)"
    elif [[ -d "$d" ]]; then echo "$t  started, no result and not waiting (see $d/steps.log)"
    else echo "$t  not started"; fi
  done
  exit 0
fi
[[ "$MODE" == start || "$MODE" == resume ]] || { echo "[atte] modes: start, resume, status"; exit 2; }

# The rule book must be confirmed before any trial runs (item 38).
grep -qE "^  38\. .*confirmed by the user on" eval/SCORING.md || {
  echo "[atte] SCORING.md item 38 is not confirmed: no secondary-arm run before it is"; exit 1; }
if ! git diff --quiet || ! git diff --cached --quiet; then
  echo "[atte] uncommitted changes in the checkout; run 'git status' and 'git pull' first"; exit 1
fi
[[ -f "$CDM" ]] || { echo "[atte] no CDM at $CDM (set ATTE_CDM)"; exit 1; }
# One GPU per model, as in every earlier run: a two-GPU session uses its first (item 36).
export CUDA_VISIBLE_DEVICES="${CUDA_VISIBLE_DEVICES%%,*}"
exit_refuse_mig || exit 1
[[ -n "$(exit_gpu_query --query-gpu=name --format=csv,noheader 2>/dev/null)" ]] || {
  echo "[atte] the balance advice may call the model: run this in a GPU session"; exit 1; }

TRIALS="${2:-$CORE}"
for t in $TRIALS; do
  [[ " $CORE " == *" $t "* ]] || { echo "[atte] $t is not a core trial: $CORE"; exit 2; }
done
[[ "$MODE" == resume && -z "${2:-}" ]] && { echo "[atte] resume needs one NCT ID"; exit 2; }

fresh_ollama() {  # a fresh server and the trial's own cache, then the manifest block
  local t="$1" out="$2" what="$3"
  # shellcheck source=/dev/null
  source hpc/interactive_ollama.sh stop > /dev/null
  # shellcheck source=/dev/null
  source hpc/interactive_ollama.sh || exit 1
  export ATTE_CACHE_DIR="$ATTE_PROJECT_DIR/replay/$LABEL/$t"  # after interactive_ollama.sh
  mkdir -p "$ATTE_CACHE_DIR"
  {
    echo "--- secondary arm, $what $(date -Is)"
    echo "job_id=${SLURM_JOB_ID:-interactive}"
    echo "node=$(hostname -s)"
    echo "git_commit=$(git rev-parse --short HEAD)"
    echo "cdm=$CDM"
    echo "draft=$DRAFTS/$t.protocol.json"
    echo "clinician_sheet=$SHEETS/$t.clinician.json"
    echo "rulebook=rulebook-v1 (SCORING.md item 38)"
    echo "flags=--repair --autonomy --balance-advice --rulebook --s8 --bootstrap 500"
    echo "gpu=$(exit_gpu_query --query-gpu=name,memory.total --format=csv,noheader)"
    echo "cuda_visible_devices=${CUDA_VISIBLE_DEVICES:-}"
    echo "ollama_version=$(curl -sf "$ATTE_OLLAMA_HOST/api/version")"
    echo "ollama_num_parallel=$OLLAMA_NUM_PARALLEL"
    echo "model=$ATTE_MODEL think=$ATTE_THINK"
    echo "llm_cache=$ATTE_CACHE_DIR"
  } >> "$out/manifest.txt"
}

report() {  # where a trial stands after a step
  local t="$1" out="$2" rc="$3"
  echo "finished=$(date -Is) exit=$rc" >> "$out/manifest.txt"
  if [[ -f "$out/result.json" ]]; then echo "[atte] $t: $(status_of "$out/result.json")"
  elif [[ -f "$out/pending.txt" ]]; then
    echo "[atte] $t: waiting for the $(cat "$out/pending.txt") review; flags: $( [[ -f "$out/rulebook_flags.json" ]] && flags_of "$out/rulebook_flags.json" || echo none) (read $out/rulebook.md)"
  else echo "[atte] $t: no result (exit $rc): see $out/steps.log"; fi
}

if [[ "$MODE" == resume ]]; then
  t="$2"; OUT="runs/$LABEL/$t"
  [[ -f "$OUT/pending.txt" ]] || { echo "[atte] $t is not waiting for a review"; exit 2; }
  fresh_ollama "$t" "$OUT" "resume $(cat "$OUT/pending.txt") review"
  uv run agentic-tte replay resume --out "$OUT" 2>&1 | tee -a "$OUT/steps.log"
  report "$t" "$OUT" "${PIPESTATUS[0]}"
else
  for t in $TRIALS; do
    OUT="runs/$LABEL/$t"
    if [[ -e "$OUT" ]]; then
      echo "[atte] $t: $OUT exists, not started again (bash hpc/replay_secondary.sh status)"
      continue
    fi
    [[ -f "$DRAFTS/$t.protocol.json" ]] || { echo "[atte] $t: no draft $DRAFTS/$t.protocol.json"; continue; }
    [[ -f "$SHEETS/$t.clinician.json" ]] || { echo "[atte] $t: no sheet $SHEETS/$t.clinician.json"; continue; }
    mkdir -p "$OUT"
    fresh_ollama "$t" "$OUT" "start"
    echo "[atte] $t: secondary-arm run in $OUT"
    uv run agentic-tte replay start --out "$OUT" --db "$CDM" --protocol "$DRAFTS/$t.protocol.json" \
      --clinician-sheet "$SHEETS/$t.clinician.json" --classification deidentified --approved \
      --bootstrap 500 --s8 --repair --autonomy --balance-advice --rulebook \
      2>&1 | tee -a "$OUT/steps.log"
    report "$t" "$OUT" "${PIPESTATUS[0]}"
  done
fi
# shellcheck source=/dev/null
source hpc/interactive_ollama.sh stop > /dev/null
echo "[atte] done; where each trial stands: bash hpc/replay_secondary.sh status"
