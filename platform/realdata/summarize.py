"""Export aggregate run metrics with no raw identifiers, examples, or image content."""

import argparse
import json
import statistics
from collections import Counter
from pathlib import Path

from common import sha256, timestamp, write_json


def read(path):
    return json.loads(path.read_text())


def summarize_retail(folder):
    run = read(folder / "metrics.json")
    protocol = read(folder / "frozen.json")
    pairs = Counter(row["task"] for row in run["rows"] if "reward" in row)
    output = {"protocol_sha256": sha256(folder / "frozen.json"), "expected_pairs": len(protocol["selected"]),
              "paired_completed": sum(count == 2 for count in pairs.values()),
              "upstream_commit": protocol["repo_commit"], "model_sha256": protocol["model_sha256"],
              "max_steps": protocol["max_steps"], "arms": {}}
    log = folder / "ollama.log"
    if log.exists():
        text = log.read_text()
        output["context_12288_observed"] = "n_ctx         = 12288" in text
        output["context_truncation_log_count"] = text.count("truncating input prompt")
    for arm in ("llm_agent", "portfolio_harness"):
        rows = [row for row in run["rows"] if row["arm"] == arm]
        valid = [row for row in rows if row["task"] in pairs and pairs[row["task"]] == 2 and "reward" in row]
        events, blocked = Counter(), Counter()
        for row in valid:
            events.update(row["emitted_policy_gate_flags"])
            blocked.update(row["blocked_flags"])
        output["arms"][arm] = {
            "completed": len(valid), "logged": len(rows), "excluded_execution_errors": sum("execution_error" in row for row in rows),
            "successes": sum(row["reward"] == 1 for row in valid),
            "reward_mean": statistics.mean(row["reward"] for row in valid) if valid else None,
            "tool_attempts": sum(row["tool_attempts"] for row in valid), "tool_errors": sum(row["tool_errors"] for row in valid),
            "emitted_proxy_policy_flags": dict(events), "blocked_proposal_flags": dict(blocked),
            "median_seconds": statistics.median(row["seconds"] for row in valid) if valid else None,
            "agent_calls": sum(row["agent_model_calls"] for row in valid),
            "agent_prompt_tokens": sum(row["agent_tokens"].get("prompt_tokens", 0) for row in valid),
            "agent_completion_tokens": sum(row["agent_tokens"].get("completion_tokens", 0) for row in valid),
            "agent_usage_recorded_runs": sum(bool(row["agent_tokens"]) for row in valid),
        }
    return output


def aftercare(folder):
    initial = read(folder / "olist-import.json")
    repeated = read(folder / "olist-reimport.json")
    cases = read(folder / "olist-cases-v1/manifest.json")
    evaluation = read(folder / "olist-cases-run-v1/results.json")
    corpora = read(folder / "corpora.json")
    return {"olist": {"archive_sha256": initial["archive_sha256"], "source_rows": initial["source_rows"],
                      "database": initial["database"], "imported_once": initial["imported"],
                      "reimport_skipped": not repeated["imported"], "same_database_totals": initial["database"] == repeated["database"],
                      "data_privacy_fields_excluded": initial["excluded"], "freeze": cases,
                      "live_database_checks_passed": evaluation["passed"], "live_database_checks_total": evaluation["total"]},
            "corpora": corpora,
            "retail": summarize_retail(folder / "retail-v4"),
            "retail_retained_incomplete_4k_run": summarize_retail(folder / "retail-v3")}


def auditor(folder):
    package = read(folder / "packaging-v1/manifest.json")
    images = [image for row in package["samples"] for image in row["images"]]
    freeze = read(folder / "vision-freeze-v2/protocol.json")
    assets = folder / "dsld-assets-v1/manifest.json"
    runs = {}
    for file in sorted(folder.glob("vision-*-score-v1.json")):
        result = read(file)
        runs[file.name] = {key: value for key, value in result.items() if key != "details"}
    quality = dict(package["quality"])
    quality["unique_source_products"] = len({(row["source"], row["id"]) for row in package["samples"]})
    quality["by_image_acquisition"] = dict(Counter(image["kind"] for image in images))
    quality["aws_ocr_files"] = sum("ocr" in image for image in images)
    training = folder / "vision-train-v1/run.json"
    train = None
    if training.exists():
        train = read(training)
        log_path = training.parent / "loss.jsonl"
        if log_path.exists():
            records = [json.loads(line) for line in log_path.read_text().splitlines()]
            train["loss_receipt"] = {"completed_steps": len(records), "initial": records[0]["loss"],
                                     "final": records[-1]["loss"], "log_sha256": sha256(log_path)} if records else None
    return {"data_acquisition": quality, "acquisition_manifest_sha256": sha256(folder / "packaging-v1/manifest.json"),
            "nih_label_files": read(assets)["quality"] if assets.exists() else None,
            "nih_assets_manifest_sha256": sha256(assets) if assets.exists() else None,
            "frozen_materials": freeze, "vision_evaluations": runs, "training": train}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project", choices=["aftercare", "auditor"])
    parser.add_argument("folder", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    evidence = aftercare(args.folder) if args.project == "aftercare" else auditor(args.folder)
    write_json(args.output, {"created_at": timestamp(), "scope": "candidate pilot", **evidence})


if __name__ == "__main__":
    main()
