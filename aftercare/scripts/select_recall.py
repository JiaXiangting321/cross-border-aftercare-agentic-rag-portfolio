"""Select once on development results and freeze before new holdout calls."""

import hashlib
import json
from datetime import datetime
from zoneinfo import ZoneInfo

from client import ROOT, save_json


def main() -> None:
    destination = ROOT / "config/recall-selection.json"
    if destination.exists():
        raise ValueError("Recall selection already frozen; preserve this experiment")
    freeze = json.loads((ROOT / "config/recall-data-freeze.json").read_text())
    summaries = {}
    for profile in ["off", "region", "policy"]:
        folder = ROOT / f"artifacts/evaluation/recall-{profile}-dev-v2"
        config = json.loads((folder / "config.json").read_text())
        summary = json.loads((folder / "summary.json").read_text())
        if (
            config["dataset_sha256"] != freeze["hashes"]["dev_recall_v2.jsonl"]
            or summary["sample_count"] != 40
        ):
            raise ValueError("Development data or count mismatch")
        summaries[profile] = summary
    baseline = summaries["off"]
    eligible = [
        profile
        for profile in summaries
        if summaries[profile]["recall_at_5"] >= baseline["recall_at_5"]
        and summaries[profile]["correctness_mean_0_to_2"]
        >= baseline["correctness_mean_0_to_2"] - 0.10
        and summaries[profile]["request_failure_rate"]
        <= baseline["request_failure_rate"]
    ]
    chosen = max(
        eligible,
        key=lambda profile: (
            summaries[profile]["recall_at_5"],
            summaries[profile]["correctness_mean_0_to_2"],
            summaries[profile]["citation_support_rate"] or 0,
            -summaries[profile]["latency_p95_seconds"],
        ),
    )
    holdout = ROOT / "data/evaluation/test_recall_v2.jsonl"
    digest = hashlib.sha256(holdout.read_bytes()).hexdigest()
    if digest != freeze["hashes"][holdout.name]:
        raise ValueError("Holdout hash changed")
    if list(
        (ROOT / "artifacts/evaluation").glob("recall-holdout-v2-*/predictions.jsonl")
    ):
        raise ValueError("Holdout must not run before selection")
    agents = json.loads((ROOT / "config/recall-agents.json").read_text())
    helper = (
        ROOT.parent
        / "backend/onyx/tools/tool_implementations/search/aftercare_ranking.py"
    )
    save_json(
        destination,
        {
            "selected_at": datetime.now(ZoneInfo("Asia/Shanghai")).isoformat(),
            "profile": chosen,
            "agent_id": agents[chosen]["id"],
            "baseline_agent_id": agents["off"]["id"],
            "development_dataset": "dev_recall_v2.jsonl",
            "holdout_dataset": holdout.name,
            "holdout_sha256": digest,
            "ranker_sha256": hashlib.sha256(helper.read_bytes()).hexdigest(),
            "protocol": json.loads(
                (ROOT / "config/recall-selection-protocol.json").read_text()
            ),
            "development": {
                profile: {key: value for key, value in summary.items() if key != "rows"}
                for profile, summary in summaries.items()
            },
            "old_test_status": "Retired regression only",
        },
    )
    print(
        "Selected",
        chosen,
        "on development Recall@5",
        summaries[chosen]["recall_at_5"],
        flush=True,
    )


if __name__ == "__main__":
    main()
