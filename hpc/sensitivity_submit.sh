#!/bin/bash
# Submit SCORING.md item 37 for every analysed run of both MIMIC arms, one CPU job per run
# (hpc/sensitivity.sbatch). Run from the repository root after `source hpc/env.sh`:
#   bash hpc/sensitivity_submit.sh            # submit
#   bash hpc/sensitivity_submit.sh status     # which runs have their sensitivity/ results
# A run that already has sensitivity/ is skipped: item 37 runs once per run. Labels default to
# the two arms (ATTE_SENS_LABELS to change). Outputs are a few kB per run.
set -uo pipefail
[[ -n "${ATTE_PROJECT_DIR:-}" ]] || { echo "[atte] source hpc/env.sh first"; exit 1; }
LABELS="${ATTE_SENS_LABELS:-mimic-autonomous-2 mimic-secondary}"

analysed() {  # 0 when the run's result.json has an analysis
  uv run python -c 'import json,sys; sys.exit(0 if json.load(open(sys.argv[1])).get("analysis") else 1)' "$1/result.json" 2>/dev/null
}

if [[ "${1:-}" == status ]]; then
  for l in $LABELS; do for d in runs/"$l"/NCT*; do
    [[ -f "$d/result.json" ]] && analysed "$d" || continue
    if [[ -f "$d/sensitivity/sensitivity.json" ]]; then echo "$d  done"
    elif [[ -d "$d/sensitivity" ]]; then echo "$d  incomplete (see logs/sens-*.out)"
    else echo "$d  not run"; fi
  done; done
  exit 0
fi

grep -qE "^  37\. .*confirmed by the user on" eval/SCORING.md || {
  echo "[atte] SCORING.md item 37 is not confirmed"; exit 1; }
if ! git diff --quiet || ! git diff --cached --quiet; then
  echo "[atte] uncommitted changes in the checkout; run 'git status' and 'git pull' first"; exit 1
fi
mkdir -p logs
n=0
for l in $LABELS; do
  for d in runs/"$l"/NCT*; do
    [[ -f "$d/result.json" ]] && analysed "$d" || continue
    if [[ -e "$d/sensitivity" ]]; then echo "[atte] $d: sensitivity/ exists, skipped"; continue; fi
    sbatch -p "$SLURM_CPU_PARTITION" --export=ALL,RUN="$d" hpc/sensitivity.sbatch && n=$((n + 1))
  done
done
echo "[atte] submitted $n job(s); progress: squeue -u $USER; results: bash hpc/sensitivity_submit.sh status"
