#!/usr/bin/env bash
set -euo pipefail
PROJECT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
export DOCKER_HOST="${AFTERCARE_DOCKER_HOST:-unix://$PROJECT_DIR/runtime/run/docker.sock}"
cd "$PROJECT_DIR/.."
docker build --network host --build-arg HTTP_PROXY=http://10.0.2.2:10808 --build-arg HTTPS_PROXY=http://10.0.2.2:10808 -f aftercare/Dockerfile.backend -t aftercare-backend:v5.1.3-recall1 .
docker build --network host --build-arg HTTP_PROXY=http://10.0.2.2:10808 --build-arg HTTPS_PROXY=http://10.0.2.2:10808 -f aftercare/Dockerfile.model -t aftercare-model:v5.1.3-final1 .
docker build --build-arg HTTP_PROXY=http://10.0.2.2:10808 --build-arg HTTPS_PROXY=http://10.0.2.2:10808 -f web/Dockerfile -t aftercare-web:v5.1.3-final3 web
