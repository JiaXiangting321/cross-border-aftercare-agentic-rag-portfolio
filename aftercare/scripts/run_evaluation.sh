#!/usr/bin/env bash
set -euo pipefail
PROJECT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
RUN_PREFIX="${1:-repeat}"
cd "$PROJECT_DIR/.."
python3 - <<'PY'
import hashlib,json
from pathlib import Path
p=Path('aftercare')
frozen=json.loads((p/'config/final-selection.json').read_text())
assert hashlib.sha256((p/'data/evaluation/test.jsonl').read_bytes()).hexdigest()==frozen['test_sha256']
assert hashlib.sha256((p/'scripts/configure_scenario.py').read_bytes()).hexdigest()==frozen['prompt_file_sha256']
PY
python3 aftercare/scripts/switch_embedding.py granite
python3 aftercare/scripts/capture_runtime.py
python3 aftercare/scripts/configure_scenario.py baseline
python3 aftercare/scripts/evaluate.py predict --run "$RUN_PREFIX-baseline-test" --split test --agent-id 1
python3 aftercare/scripts/evaluate.py judge --run "$RUN_PREFIX-baseline-test"
python3 aftercare/scripts/evaluate.py summarize --run "$RUN_PREFIX-baseline-test"
python3 aftercare/scripts/configure_scenario.py constrained
python3 aftercare/scripts/evaluate.py predict --run "$RUN_PREFIX-final-test" --split test --agent-id 2
python3 aftercare/scripts/evaluate.py judge --run "$RUN_PREFIX-final-test"
python3 aftercare/scripts/evaluate.py summarize --run "$RUN_PREFIX-final-test"
python3 aftercare/scripts/publish_reports.py
