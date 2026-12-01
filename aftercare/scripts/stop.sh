#!/usr/bin/env bash
set -euo pipefail
PROJECT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
bash "$PROJECT_DIR/scripts/compose.sh" stop --timeout 60
systemctl --user stop aftercare-agentic-ollama.service 2>/dev/null || true
systemctl --user stop aftercare-ollama.service aftercare-docker.service
