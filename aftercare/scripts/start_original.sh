#!/usr/bin/env bash
set -euo pipefail
PROJECT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
systemctl --user start aftercare-docker.service aftercare-ollama.service
export DOCKER_HOST="${AFTERCARE_DOCKER_HOST:-unix://$PROJECT_DIR/runtime/run/docker.sock}"
for attempt in {1..60}; do
  if docker info >/dev/null 2>&1; then
    break
  fi
  if [[ "$attempt" == 60 ]]; then
    echo "Project Docker did not become ready" >&2
    exit 1
  fi
  sleep 1
done
bash "$PROJECT_DIR/scripts/compose.sh" up -d --wait --wait-timeout 900
bash "$PROJECT_DIR/scripts/compose.sh" restart nginx
python3 "$PROJECT_DIR/scripts/health.py"
