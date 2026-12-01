#!/usr/bin/env bash
set -euo pipefail
PROJECT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
export CUDA_VISIBLE_DEVICES="${AFTERCARE_GPU_UUID:-GPU-2be20cb2-e766-f1f6-f2ca-cfdbe8e32df6}"
export OLLAMA_HOST=127.0.0.1:11445
export OLLAMA_MODELS="$PROJECT_DIR/runtime/models"
export OLLAMA_NUM_PARALLEL=1
export OLLAMA_MAX_LOADED_MODELS=2
export OLLAMA_CONTEXT_LENGTH=8192
export OLLAMA_KEEP_ALIVE=30m
exec "$PROJECT_DIR/runtime/ollama/bin/ollama" serve
