#!/usr/bin/env bash
set -euo pipefail
PROJECT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
export CUDA_VISIBLE_DEVICES="${AFTERCARE_GPU_UUID:?Select one available GPU UUID explicitly}"
export OLLAMA_HOST=127.0.0.1:11446
export OLLAMA_MODELS="$PROJECT_DIR/runtime/models"
export OLLAMA_NUM_PARALLEL=1
export OLLAMA_MAX_LOADED_MODELS=1
export OLLAMA_CONTEXT_LENGTH=16384
export OLLAMA_KEEP_ALIVE=30m
exec "$PROJECT_DIR/runtime/ollama/bin/ollama" serve
