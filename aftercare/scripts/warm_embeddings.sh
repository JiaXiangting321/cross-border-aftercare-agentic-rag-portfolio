#!/usr/bin/env bash
set -euo pipefail
PROJECT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
export DOCKER_HOST="${AFTERCARE_DOCKER_HOST:-unix://$PROJECT_DIR/runtime/run/docker.sock}"
docker run --rm --network host \
  --env HTTP_PROXY=http://10.0.2.2:10808 --env HTTPS_PROXY=http://10.0.2.2:10808 \
  --env HF_HUB_DISABLE_XET=1 --env OMP_NUM_THREADS=4 --env MKL_NUM_THREADS=4 \
  --volume aftercare_model_cache_huggingface:/app/.cache/huggingface \
  aftercare-model:v5.1.3-final1 /app/.venv/bin/python -c \
  'from model_server.embedding_model_loader import load_embedding_model; import sys; model = load_embedding_model(sys.argv[1]); print(model.encode(["缓存验证"]).shape)' \
  "${1:-ibm-granite/granite-embedding-97m-multilingual-r2}"
