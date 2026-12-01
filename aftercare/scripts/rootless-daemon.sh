#!/usr/bin/env bash
set -euo pipefail
PROJECT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
mkdir -p "$PROJECT_DIR/runtime/run"
chmod 700 "$PROJECT_DIR/runtime/run"
export XDG_RUNTIME_DIR="$PROJECT_DIR/runtime/run"
export _DOCKERD_ROOTLESS_CHILD=1
# The host proxy listens on loopback. Slirp exposes it at its host gateway.
export HTTP_PROXY="${AFTERCARE_DOCKER_PROXY:-http://10.0.2.2:10808}"
export HTTPS_PROXY="$HTTP_PROXY"
export NO_PROXY="localhost,127.0.0.1,::1"
exec rootlesskit --state-dir="$PROJECT_DIR/runtime/rootlesskit-proxy" \
  --net=slirp4netns --mtu=65520 --port-driver=builtin \
  --copy-up=/etc --copy-up=/run --propagation=rslave \
  dockerd-rootless.sh --data-root "$PROJECT_DIR/runtime/docker" \
  --exec-root "$PROJECT_DIR/runtime/exec" \
  --pidfile "$PROJECT_DIR/runtime/dockerd.pid" \
  --host "unix://$PROJECT_DIR/runtime/run/docker.sock" \
  --storage-driver fuse-overlayfs
