"""Run frozen old-set regression, then a new paired same-policy holdout."""

import argparse
import hashlib
import json
import subprocess
import sys

from client import ROOT


def run(name: str, dataset: str, agent_id: int) -> None:
    for action in ["predict", "judge", "summarize"]:
        command = [
            sys.executable,
            str(ROOT / "scripts/evaluate.py"),
            action,
            "--run",
            name,
            "--split",
            "test",
            "--dataset",
            dataset,
            "--agent-id",
            str(agent_id),
        ]
        subprocess.run(command, check=True)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--prefix", default="recall")
    args = parser.parse_args()
    selection = json.loads((ROOT / "config/recall-selection.json").read_text())
    path = ROOT / "data/evaluation" / selection["holdout_dataset"]
    if hashlib.sha256(path.read_bytes()).hexdigest() != selection["holdout_sha256"]:
        raise ValueError("Frozen holdout hash mismatch")
    helper = (
        ROOT.parent
        / "backend/onyx/tools/tool_implementations/search/aftercare_ranking.py"
    )
    if hashlib.sha256(helper.read_bytes()).hexdigest() != selection["ranker_sha256"]:
        raise ValueError("Selected ranker source has changed")
    run(args.prefix + "-regression-v1-test", "test.jsonl", selection["agent_id"])
    run(
        args.prefix + "-holdout-v2-off-test",
        selection["holdout_dataset"],
        selection["baseline_agent_id"],
    )
    run(
        args.prefix + "-holdout-v2-final-test",
        selection["holdout_dataset"],
        selection["agent_id"],
    )
    subprocess.run(
        [sys.executable, str(ROOT / "scripts/publish_reports.py")], check=True
    )


if __name__ == "__main__":
    main()
