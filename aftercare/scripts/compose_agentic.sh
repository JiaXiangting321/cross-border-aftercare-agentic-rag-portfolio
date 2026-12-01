#!/usr/bin/env bash
set -euo pipefail
PROJECT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
export DOCKER_HOST="${AFTERCARE_DOCKER_HOST:-unix://$PROJECT_DIR/runtime/run/docker.sock}"
export AFTERCARE_AGENTIC_PERSONA_IDS="$(python3 -c 'import json,sys; print("0," + str(json.load(open(sys.argv[1]))["id"]))' "$PROJECT_DIR/config/agentic-agent.json")"
exec "$PROJECT_DIR/runtime/bin/docker-compose" \
  --project-name aftercare \
  --project-directory "$PROJECT_DIR/../deployment/docker_compose" \
  --env-file "$PROJECT_DIR/.env" \
  -f "$PROJECT_DIR/../deployment/docker_compose/docker-compose.yml" \
  -f "$PROJECT_DIR/compose.local.yml" \
  -f "$PROJECT_DIR/compose.product.yml" \
  -f "$PROJECT_DIR/compose.agentic.yml" "$@"
