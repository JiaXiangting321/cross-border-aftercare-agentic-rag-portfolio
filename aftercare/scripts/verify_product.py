"""Verify actual report values and the mandatory-search negative path."""

import json

from client import ROOT, OnyxClient, save_json
from evaluate import read_jsonl


def main() -> None:
    client = OnyxClient()
    dashboard = client.request("GET", "/admin/aftercare/evaluation")
    report_runs = {row["run"]: row for row in dashboard["runs"]}
    checks = {}
    for run in ["acceptance-baseline-test", "acceptance-final-test"]:
        path = ROOT / f"artifacts/evaluation/{run}"
        summary = json.loads((path / "summary.json").read_text())
        assert summary["sample_count"] == summary["expected_sample_count"] == 60
        assert report_runs[run]["sample_count"] == 60
        for key in ["recall_at_5", "correctness_mean_0_to_2", "latency_p95_seconds"]:
            assert report_runs[run]["metrics"][key] == summary[key]
        predictions = read_jsonl(path / "predictions.jsonl")
        searches = sum(
            any(
                call["tool_name"] == "internal_search"
                for call in (row["response"] or {}).get("tool_calls", [])
            )
            for row in predictions
        )
        checks[run] = {
            "sample_count": len(predictions),
            "requests_with_internal_search": searches,
        }
    assert checks["acceptance-final-test"]["requests_with_internal_search"] == 60
    agent = next(
        row
        for row in client.request("GET", "/persona")
        if row["name"] == "跨境电商售后知识助手"
    )
    failed = client.request(
        "POST",
        "/chat/send-chat-message",
        {
            "message": "日本站退货政策是什么？",
            "chat_session_info": {"persona_id": agent["id"]},
            "allowed_tool_ids": [],
            "stream": False,
            "include_citations": True,
        },
    )
    assert failed.get("error_msg"), "Missing mandatory search must return an error"
    assert not failed.get("answer"), "Missing mandatory search must not guess an answer"
    save_json(
        ROOT / "artifacts/verification/product-api.json",
        {
            "report_values_match_artifacts": True,
            "runs": checks,
            "missing_required_tool_response": failed,
            "human_reviewed": False,
        },
    )
    print(json.dumps(checks, ensure_ascii=False))


if __name__ == "__main__":
    main()
