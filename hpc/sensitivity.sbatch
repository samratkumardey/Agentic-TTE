#!/bin/bash
# SCORING.md item 37 (confirmed 2026-12-04) on one finished Replay run: S-P, S-W and S-MI from
# the run's own analysis frame, written to <run>/sensitivity/ (aggregates only, small cells
# suppressed). CPU only; no Ollama, no GPU, the Replay is not rerun. Submitted per run by
# hpc/sensitivity_submit.sh, from the repository root after `source hpc/env.sh`:
#   sbatch -p "$SLURM_CPU_PARTITION" --export=ALL,RUN=runs/mimic-secondary/NCT02568722 hpc/sensitivity.sbatch
# Prints no estimate: they stay in sensitivity.json until the Concordance agent scores them.
#SBATCH --job-name=atte-sens
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=8
#SBATCH --mem=32G
#SBATCH --time=2-00:00:00
#SBATCH --output=logs/sens-%j.out

set -euo pipefail
cd "${SLURM_SUBMIT_DIR:-.}"
export PATH="$HOME/.local/bin:$PATH"   # uv
source "${ATTE_ENV:-hpc/env.sh}"
: "${RUN:?pass RUN=runs/<label>/<NCT> with --export}"
mkdir -p logs
echo "[atte] $(date -u +%FT%TZ) item 37 on $RUN (job ${SLURM_JOB_ID:-local}, $(hostname -s))"
uv run agentic-tte replay sensitivity --out "$RUN"
echo "[atte] $(date -u +%FT%TZ) done: $RUN/sensitivity/"
