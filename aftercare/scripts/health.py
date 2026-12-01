"""Check authenticated APIs, each business document, and an optional chat."""

import argparse
import json
import urllib.error
import urllib.request
from datetime import datetime
from zoneinfo import ZoneInfo

from client import ROOT, OnyxClient, save_json


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--chat", action="store_true")
    parser.add_argument("--label", default="health")
    args = parser.parse_args()
    client = OnyxClient()
    manifest = json.loads((ROOT / "data/manifest.json").read_text())
    expected = {row["document_id"] for row in manifest["documents"]}
    verified = set()
    for doc_id in sorted(expected):
        response = client.request(
            "POST", "/admin/search", {"query": doc_id, "filters": {}}
        )
        if doc_id in {doc["document_id"] for doc in response["documents"]}:
            verified.add(doc_id)
    if verified != expected:
        raise RuntimeError(
            f"Missing searchable documents: {sorted(expected - verified)}"
        )
    report = client.request("GET", "/admin/aftercare/evaluation")
    result = {
        "checked_at": datetime.now(ZoneInfo("Asia/Shanghai")).isoformat(),
        "base_url": client.base,
        "verified_document_ids": sorted(verified),
        "evaluation_run_count": len(report["runs"]),
        "search_settings": client.request(
            "GET", "/search-settings/get-current-search-settings"
        ),
    }
    anonymous = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        anonymous.open(client.base + "/api/admin/aftercare/evaluation", timeout=20)
        raise AssertionError("Anonymous evaluation access must be denied")
    except urllib.error.HTTPError as error:
        if error.code not in (401, 403):
            raise
        result["anonymous_status"] = error.code
    if args.chat:
        agent = next(
            row
            for row in client.request("GET", "/persona")
            if row["name"] == "跨境电商售后知识助手"
        )
        response = client.request(
            "POST",
            "/chat/send-chat-message",
            {
                "message": "日本站退款在什么环节发起？",
                "chat_session_info": {"persona_id": agent["id"]},
                "stream": False,
                "include_citations": True,
            },
        )
        if (
            response.get("error_msg")
            or not response.get("citation_info")
            or not response.get("top_documents")
        ):
            raise AssertionError(
                "Chat must return an answer, retrieved documents, and citations"
            )
        result["chat"] = response
    save_json(ROOT / f"artifacts/verification/{args.label}.json", result)
    print(
        json.dumps(
            {
                "searchable_documents": len(verified),
                "evaluation_runs": len(report["runs"]),
                "anonymous_status": result["anonymous_status"],
            }
        )
    )


if __name__ == "__main__":
    main()
