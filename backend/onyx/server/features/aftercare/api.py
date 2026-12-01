import os
from pathlib import Path

from fastapi import APIRouter, Depends

from onyx.auth.permissions import require_permission
from onyx.db.enums import Permission
from onyx.db.models import User
from onyx.server.features.aftercare.models import EvaluationDashboard

router = APIRouter(prefix="/admin/aftercare")
ARTIFACT_DIR = Path(
    os.environ.get("AFTERCARE_EVALUATION_DIR", "/app/aftercare/evaluation")
)


@router.get("/evaluation")
def read_evaluation(
    _: User = Depends(require_permission(Permission.FULL_ADMIN_PANEL_ACCESS)),
) -> EvaluationDashboard:
    report_path = ARTIFACT_DIR / "reports.json"
    if not report_path.is_file():
        return EvaluationDashboard(state="pending", runs=[])
    return EvaluationDashboard.model_validate_json(report_path.read_text())
