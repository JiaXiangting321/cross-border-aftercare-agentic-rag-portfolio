#!/usr/bin/env bash
set -euo pipefail
PROJECT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
systemctl --user start aftercare-docker.service
if systemctl --user cat aftercare-agentic-ollama.service >/dev/null 2>&1; then
  systemctl --user start aftercare-agentic-ollama.service
else
  candidate_gpu="${AFTERCARE_GPU_UUID:-}"
  if [[ -z "$candidate_gpu" ]]; then
    echo "Select a free GPU with AFTERCARE_GPU_UUID, then rerun this command." >&2
    exit 1
  fi
  systemd-run --user --unit=aftercare-agentic-ollama --collect \
    --property="WorkingDirectory=$PROJECT_DIR/.." \
    --property="StandardOutput=append:$PROJECT_DIR/artifacts/environment/agentic-ollama.log" \
    --property="StandardError=append:$PROJECT_DIR/artifacts/environment/agentic-ollama.log" \
    --setenv="AFTERCARE_GPU_UUID=$candidate_gpu" \
    /bin/bash "$PROJECT_DIR/scripts/model-agentic.sh"
fi
bash "$PROJECT_DIR/scripts/compose_agentic.sh" up -d --wait --wait-timeout 900
bash "$PROJECT_DIR/scripts/compose_agentic.sh" restart nginx
echo "Open http://127.0.0.1:13820/app?agentId=$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["id"])' "$PROJECT_DIR/config/agentic-agent.json")"
