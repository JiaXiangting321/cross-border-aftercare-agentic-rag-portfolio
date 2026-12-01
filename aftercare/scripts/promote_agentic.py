"""Promote an evaluated Agentic build through native configuration APIs."""

import argparse
import json
from datetime import datetime
from zoneinfo import ZoneInfo

from client import ROOT, OnyxClient, save_json


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--run", required=True)
    args = parser.parse_args()
    if not args.run.replace("-", "").replace("_", "").isalnum():
        raise ValueError("Invalid run name")
    folder = ROOT / "artifacts/evaluation" / args.run
    summary = json.loads((folder / "summary.json").read_text())
    config = json.loads((folder / "config.json").read_text())
    if (
        summary["sample_count"] != 60
        or summary["request_failure_rate"] != 0
        or summary["judge_failure_count"] != 0
        or config["agent"]["id"] != 6
    ):
        raise ValueError("Complete the 60-question regression without request failures")
    client = OnyxClient()
    selected = client.request("GET", "/persona/6")
    original = client.request("GET", "/persona/2")
    providers = client.request("GET", "/admin/llm/provider")
    provider, model = next(
        (p, m)
        for p in providers["providers"]
        for m in p["model_configurations"]
        if m["id"] == selected["default_model_configuration_id"]
    )
    original_model = next(
        m["id"]
        for p in providers["providers"]
        if p["name"] == "Aftercare Local"
        for m in p["model_configurations"]
        if m["name"] == "qwen2.5:7b"
    )
    stamp = datetime.now(ZoneInfo("Asia/Shanghai")).strftime("%Y%m%d-%H%M%S")
    snapshot = (
        ROOT / "artifacts/configuration" / f"agentic-before-promotion-{stamp}.json"
    )
    save_json(
        snapshot,
        {
            "original_agent": original,
            "selected_agent": selected,
            "default_text": providers.get("default_text"),
            "default_assistant": client.request(
                "GET", "/admin/default-assistant/configuration"
            ),
        },
    )
    old_payload = {
        "name": "售后原版RAG对照",
        "description": original["description"],
        "document_set_ids": [row["id"] for row in original["document_sets"]],
        "tool_ids": [row["id"] for row in original["tools"]],
        "default_model_configuration_id": original_model,
        "system_prompt": original["system_prompt"],
        "replace_base_system_prompt": original["replace_base_system_prompt"],
        "task_prompt": original["task_prompt"],
        "datetime_aware": original["datetime_aware"],
        "starter_messages": original["starter_messages"],
    }
    client.request("PATCH", "/persona/2", old_payload)
    payload = {
        "name": "跨境电商售后知识助手",
        "description": "Agentic RAG：自主检索、补搜、日期计算与证据核验；模拟政策，不执行退款。",
        "document_set_ids": [row["id"] for row in selected["document_sets"]],
        "tool_ids": [row["id"] for row in selected["tools"]],
        "default_model_configuration_id": model["id"],
        "system_prompt": selected["system_prompt"],
        "replace_base_system_prompt": selected["replace_base_system_prompt"],
        "task_prompt": selected["task_prompt"],
        "datetime_aware": selected["datetime_aware"],
        "starter_messages": original["starter_messages"],
    }
    selected = client.request("PATCH", "/persona/6", payload)
    client.request(
        "PATCH",
        "/admin/default-assistant",
        {"tool_ids": [1], "system_prompt": selected["system_prompt"]},
    )
    client.request(
        "POST",
        "/admin/llm/default",
        {"provider_id": provider["id"], "model_name": model["name"]},
    )
    save_json(ROOT / "config/agentic-agent.json", selected)
    save_json(
        ROOT / "config/agentic-product.json",
        {
            "architecture": "Agentic RAG",
            "agent_id": selected["id"],
            "default_chat_agent_id": 0,
            "original_comparison_agent_id": 2,
            "model_configuration_id": model["id"],
            "runtime": config["runtime"],
            "regression_run": args.run,
            "regression_quality": {k: v for k, v in summary.items() if k != "rows"},
            "previous_configuration": str(snapshot.relative_to(ROOT)),
            "scope": "User-selected final architecture; exposed-set regression, not unseen business accuracy or production approval",
        },
    )
    print("Agentic is the product Agent and default model; original Agent2 is retained")


if __name__ == "__main__":
    main()
