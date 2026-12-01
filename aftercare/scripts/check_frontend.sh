#!/usr/bin/env bash
set -euo pipefail
PROJECT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
export DOCKER_HOST="${AFTERCARE_DOCKER_HOST:-unix://$PROJECT_DIR/runtime/run/docker.sock}"
cd "$PROJECT_DIR/.."
if ! docker image inspect aftercare-web-check:v5.1.3 >/dev/null 2>&1; then
  docker build --build-arg HTTP_PROXY=http://10.0.2.2:10808 --build-arg HTTPS_PROXY=http://10.0.2.2:10808 --target builder -f web/Dockerfile -t aftercare-web-check:v5.1.3 web
fi
mapfile -t files < <(git diff --name-only HEAD -- web/src)
web_files=("${files[@]#web/}")
docker run --rm --volume "$PWD/web/src:/app/src" aftercare-web-check:v5.1.3 /app/node_modules/.bin/oxfmt "${web_files[@]}"
docker run --rm --volume "$PWD/web/src:/app/src:ro" aftercare-web-check:v5.1.3 /app/node_modules/.bin/oxfmt --check "${web_files[@]}"
docker run --rm --volume "$PWD/web/src:/app/src:ro" --volume "$PWD/web/tools:/app/tools:ro" aftercare-web-check:v5.1.3 /app/node_modules/.bin/oxlint "${web_files[@]}"
