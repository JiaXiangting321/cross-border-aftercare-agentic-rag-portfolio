#!/usr/bin/env bash
set -euo pipefail
PROJECT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
REPOSITORY_DIR="$(cd -- "$PROJECT_DIR/.." && pwd)"
mkdir -p "$PROJECT_DIR/runtime/systemd" "$PROJECT_DIR/artifacts/environment"
for service in docker ollama; do
  if [[ "$service" == docker ]]; then
    script=rootless-daemon.sh
  else
    script=model-server.sh
  fi
  unit="$PROJECT_DIR/runtime/systemd/aftercare-$service.service"
  cat > "$unit" <<EOF
[Unit]
Description=Aftercare project $service

[Service]
Type=simple
WorkingDirectory=$REPOSITORY_DIR
ExecStart=/bin/bash $PROJECT_DIR/scripts/$script
Restart=on-failure
RestartSec=5
TimeoutStopSec=60
Environment=HTTP_PROXY=http://127.0.0.1:10808
Environment=HTTPS_PROXY=http://127.0.0.1:10808
Environment=AFTERCARE_GPU_UUID=${AFTERCARE_GPU_UUID:-GPU-2be20cb2-e766-f1f6-f2ca-cfdbe8e32df6}
StandardOutput=append:$PROJECT_DIR/artifacts/environment/systemd-$service.log
StandardError=append:$PROJECT_DIR/artifacts/environment/systemd-$service.log

[Install]
WantedBy=default.target
EOF
  systemctl --user link "$unit"
done
systemctl --user daemon-reload
systemctl --user enable --now aftercare-docker.service aftercare-ollama.service
systemctl --user is-active aftercare-docker.service aftercare-ollama.service
