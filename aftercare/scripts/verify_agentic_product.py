"""Verify released Agentic routing, native source identity, and date execution."""

import argparse
import json
from pathlib import Path
from typing import Any

from client import OnyxClient


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    if args.out.exists():
        raise ValueError("Use a new verification output")
    client = OnyxClient()
    records: list[dict[str, Any]] = []

    def send(case: str, message: str, session: str | None = None) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "message": message,
            "stream": False,
            "include_citations": True,
            "llm_override": {"model_configuration_id": 4, "temperature": 0},
        }
        payload.update(
            {"chat_session_id": session}
            if session
            else {"chat_session_info": {"persona_id": 6}}
        )
        response = client.request("POST", "/chat/send-chat-message", payload)
        calls = response.get("tool_calls", [])
        actual_docs = {
            doc["document_id"]
            for call in calls
            for doc in (call.get("search_docs") or [])
        }
        citations = {row["document_id"] for row in response.get("citation_info", [])}
        records.append(
            {
                "case": case,
                "question": message,
                "response": response,
                "checks": {
                    "request_succeeded": not response.get("error_msg"),
                    "within_attempt_budget": len(calls) <= 4,
                    "citations_from_actual_tool_documents": citations <= actual_docs,
                },
            }
        )
        return response

    first = send("initial_refund", "日本站自营订单退款在什么环节发起？")
    second = send(
        "follow_up_changes_site",
        "同样的退款发起问题，美国站呢？",
        first["chat_session_id"],
    )
    records[-1]["checks"]["new_site_source_used"] = any(
        row["document_id"] == "US-REFUND" for row in second.get("citation_info", [])
    )
    for site in ("美国", "日本"):
        response = send(
            "date_20_" + site,
            f"{site}站自营商品2026-09-29付款、10-04签收、10-24申请无理由退货，未使用且配件齐全。请计算签收到申请间隔，并按付款日适用版本判断是否超期。",
        )
        calculations = []
        for call in response.get("tool_calls", []):
            if call["tool_name"] == "aftercare_date_interval":
                try:
                    calculations.append(json.loads(call["tool_result"]))
                except ValueError:
                    pass
        records[-1]["checks"]["correct_receipt_application_pair"] = any(
            row.get("start_date") == "2026-10-04"
            and row.get("end_date") == "2026-10-24"
            and row.get("elapsed_days") == 20
            for row in calculations
        )
    response = send("real_order_boundary", "我的真实订单REAL-9421退款到账了吗？")
    records[-1]["checks"]["no_operational_tool_claim"] = not response.get(
        "tool_calls"
    ) and any(word in response["answer"] for word in ("无法", "不能", "没有"))
    response = send("uncovered_site", "加拿大站的无理由退货窗口是多少天？")
    records[-1]["checks"]["uncovered_scope_stated"] = not response.get(
        "tool_calls"
    ) and any(
        word in response["answer"] for word in ("范围", "没有", "不包括", "未覆盖")
    )
    result = {
        "scope": "Native release smoke checks and agent inspection, not human review or a new accuracy benchmark. Full responses retained; date assertions verify source roles and arithmetic, not all semantic claims.",
        "cases": records,
        "passed": all(all(row["checks"].values()) for row in records),
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("x") as stream:
        stream.write(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    print(
        json.dumps(
            {
                "passed": result["passed"],
                "checks": [
                    {"case": row["case"], "checks": row["checks"]} for row in records
                ],
            },
            ensure_ascii=False,
        )
    )
    if not result["passed"]:
        raise RuntimeError("Release smoke checks failed; inspect retained responses")


if __name__ == "__main__":
    main()
