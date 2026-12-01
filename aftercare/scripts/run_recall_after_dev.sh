#!/usr/bin/env bash
set -euo pipefail
PROJECT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$PROJECT_DIR/.."
for attempt in {1..1200}; do
  if [[ -f aftercare/artifacts/evaluation/recall-policy-dev-v2/summary.json ]]; then
    break
  fi
  if [[ "$attempt" == 1200 ]]; then
    echo "Development comparison not finished; no holdout calls made" >&2
    exit 1
  fi
  sleep 3
done
python3 aftercare/scripts/select_recall.py
python3 aftercare/scripts/run_recall_evaluation.py
for run in recall-off-dev-v2 recall-region-dev-v2 recall-policy-dev-v2 recall-regression-v1-test recall-holdout-v2-off-test recall-holdout-v2-final-test; do
  python3 aftercare/scripts/recall_diagnostics.py "$run"
done
