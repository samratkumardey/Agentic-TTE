#!/bin/bash
# The trial set a script runs on, never typed by hand (source this file, then call it):
#   core    the 12 core trials: the "core" flags in eval/reference/replay_selection.json
#   breadth the 10 held-out breadth trials (SCORING items 13 and 39): BREADTH in
#           eval/emulability.py, the list the clinician's labels (item 40) cover
# Prints the NCT IDs on one line, or fails if the set is unknown or not the expected size.
atte_trial_set() {
  local set="$1" ids n want
  case "$set" in
    core)
      ids="$(uv run python -c "import json; d = json.load(open('eval/reference/replay_selection.json', encoding='utf-8')); print(' '.join(r['nct_id'] for r in d['candidates'] if r.get('core')))")"
      want=12 ;;
    breadth)
      ids="$(uv run python -c "import sys; sys.path.insert(0, 'eval'); from emulability import BREADTH; print(' '.join(BREADTH))")"
      want=10 ;;
    *) echo "[atte] the trial set is core or breadth, not '$set'" >&2; return 1 ;;
  esac
  n="$(wc -w <<< "$ids")"
  if [[ "$n" != "$want" ]]; then
    echo "[atte] expected $want $set trials, found $n" >&2
    return 1
  fi
  echo "$ids"
}
