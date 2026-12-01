"""Verify published holdout metrics and the selected public Agent's real route."""

import json

from client import ROOT, OnyxClient, save_json
from evaluate import read_jsonl


def main() -> None:
    client = OnyxClient()
    reports = {
        row["run"]: row
        for row in client.request("GET", "/admin/aftercare/evaluation")["runs"]
    }
    values = {}
    for run in [
        "recall-holdout-v2-off-test",
        "recall-holdout-v2-final-test",
        "recall-regression-v1-test",
    ]:
        summary = json.loads(
            (ROOT / f"artifacts/evaluation/{run}/summary.json").read_text()
        )
        if summary["sample_count"] != 60:
            raise ValueError("Incomplete evaluation")
        for metric in ["recall_at_5", "correctness_mean_0_to_2", "latency_p95_seconds"]:
            if reports[run]["metrics"][metric] != summary[metric]:
                raise ValueError(f"API metric mismatch: {run}/{metric}")
        values[run] = reports[run]["metrics"]["recall_at_5"]
    question = next(
        row
        for row in read_jsonl(ROOT / "data/evaluation/dev_recall_v2.jsonl")
        if row["question_id"] == "retired_dev_test_005"
    )
    selection = json.loads((ROOT / "config/recall-selection.json").read_text())
    decision = json.loads(
        (ROOT / "artifacts/verification/recall-release-decision.json").read_text()
    )
    optimized_agent_id = 2 if decision["enable_default"] else selection["agent_id"]
    response = client.request(
        "POST",
        "/chat/send-chat-message",
        {
            "message": question["question"],
            "chat_session_info": {"persona_id": optimized_agent_id},
            "stream": False,
            "include_citations": True,
        },
    )
    ids = list(dict.fromkeys(row["document_id"] for row in response["top_documents"]))
    if (
        response.get("error_msg")
        or not response.get("citation_info")
        or not set(question["expected_doc_ids"]) <= set(ids[:5])
    ):
        raise ValueError(
            "Selected public Agent did not retrieve the development probe evidence"
        )
    known = {
        row["document_id"]
        for row in json.loads((ROOT / "data/manifest.json").read_text())["documents"]
    }
    if not set(ids) <= known:
        raise ValueError("Unexpected document outside the mock corpus")
    save_json(
        ROOT / "artifacts/verification/recall-product.json",
        {
            "published_values_match": True,
            "recall_at_5": values,
            "optimized_agent_id": optimized_agent_id,
            "default_enabled": decision["enable_default"],
            "probe_question_id": question["question_id"],
            "top_5": ids[:5],
            "response": response,
            "source": "Actual API through web proxy; development probe, not a held-out score",
        },
    )
    print(json.dumps(values))


if __name__ == "__main__":
    main()
