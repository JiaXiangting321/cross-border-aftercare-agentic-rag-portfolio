"""Accept completed results, deploy the allowed scope, and verify the live UI."""

import json
import os
import subprocess
import sys
import time

from client import ROOT


def main() -> None:
    deadline = time.monotonic() + 3600
    while time.monotonic() < deadline:
        path = ROOT / "artifacts/evaluation/reports.json"
        reports = json.loads(path.read_text())
        if any(row["run"] == "recall-holdout-v2-final-test" for row in reports["runs"]):
            break
        time.sleep(3)
    else:
        raise TimeoutError(
            "Recall evaluation did not finish; application scope unchanged"
        )
    for script in ["deploy_recall.py", "verify_recall.py"]:
        subprocess.run([sys.executable, str(ROOT / "scripts" / script)], check=True)
    subprocess.run(
        [sys.executable, str(ROOT / "scripts/health.py"), "--label", "recall-final"],
        check=True,
    )
    decision = json.loads(
        (ROOT / "artifacts/verification/recall-release-decision.json").read_text()
    )
    agent_id = 2 if decision["enable_default"] else decision["selected_agent_id"]
    environment = {
        **os.environ,
        "PLAYWRIGHT_BROWSERS_PATH": str(ROOT / "runtime/browsers"),
    }
    subprocess.run(
        [
            str(ROOT / "runtime/browser-venv/bin/python"),
            str(ROOT / "scripts/browser_e2e.py"),
            "--label",
            "recall",
            "--agent-id",
            str(agent_id),
            "--evaluation-run",
            "recall-holdout-v2-final-test",
        ],
        env=environment,
        check=True,
    )
    print(
        "Recall deployment and browser verification complete. Default enabled:",
        decision["enable_default"],
    )


if __name__ == "__main__":
    main()
