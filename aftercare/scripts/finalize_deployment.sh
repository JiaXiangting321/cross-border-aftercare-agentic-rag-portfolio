#!/usr/bin/env bash
set -euo pipefail
PROJECT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$PROJECT_DIR/.."
while ! python3 -c 'import json; from pathlib import Path; p=Path("aftercare/artifacts/evaluation/reports.json"); assert p.exists(); assert any(r["run"]=="acceptance-final-test" for r in json.loads(p.read_text())["runs"])' 2>/dev/null; do
  sleep 3
done
bash aftercare/scripts/check_frontend.sh > aftercare/artifacts/environment/frontend-checks.log 2>&1
export DOCKER_HOST="unix://$PROJECT_DIR/runtime/run/docker.sock"
docker build --network host --build-arg HTTP_PROXY=http://10.0.2.2:10808 --build-arg HTTPS_PROXY=http://10.0.2.2:10808 -f aftercare/Dockerfile.backend -t aftercare-backend:v5.1.3-recall1 . > aftercare/artifacts/environment/backend-delivery-build.log 2>&1
docker build --build-arg HTTP_PROXY=http://10.0.2.2:10808 --build-arg HTTPS_PROXY=http://10.0.2.2:10808 -f web/Dockerfile -t aftercare-web:v5.1.3-final3 web > aftercare/artifacts/environment/web-delivery-build.log 2>&1
python3 - <<'PY'
from pathlib import Path
p=Path('aftercare')
for file in ['compose.product.yml','scripts/build.sh']:
 q=p/file;s=q.read_text().replace('aftercare-backend:v5.1.3-final1','aftercare-backend:v5.1.3-recall1').replace('aftercare-web:v5.1.3-final1','aftercare-web:v5.1.3-final3');q.write_text(s)
PY
bash aftercare/scripts/compose.sh up -d --wait --wait-timeout 900 > aftercare/artifacts/environment/delivery-start.log 2>&1
bash "$PROJECT_DIR/scripts/compose.sh" restart nginx
python3 aftercare/scripts/configure_default.py
python3 aftercare/scripts/verify_product.py
python3 aftercare/scripts/health.py --chat --label before-restart
python3 aftercare/scripts/prepare_audit.py
