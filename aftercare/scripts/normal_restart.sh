#!/usr/bin/env bash
set -euo pipefail
PROJECT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$PROJECT_DIR/.."
python3 aftercare/scripts/health.py --chat --label before-restart
bash aftercare/scripts/stop.sh
bash aftercare/scripts/start.sh
python3 aftercare/scripts/health.py --chat --label after-restart
python3 aftercare/scripts/verify_restart.py
python3 aftercare/scripts/capture_runtime.py
