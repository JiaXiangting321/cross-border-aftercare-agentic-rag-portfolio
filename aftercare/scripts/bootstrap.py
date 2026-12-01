"""Configure the local provider and import only the business corpus."""

import argparse
import hashlib
import json
import time

from client import ROOT, OnyxClient, save_json


def corpus_pair(client: OnyxClient) -> int:
    pairs = client.request("GET", "/manage/admin/connector/status")
    pair = next((pair for pair in pairs if pair["name"] == "跨境售后模拟知识库"), None)
    if pair is not None:
        return int(pair["cc_pair_id"])
    result = client.request(
        "POST",
        "/manage/admin/connector-with-mock-credential?paused=true",
        {
            "name": "跨境售后模拟知识库",
            "source": "ingestion_api",
            "input_type": "load_state",
            "connector_specific_config": {},
            "refresh_freq": None,
            "access_type": "public",
        },
    )
    save_json(ROOT / "artifacts/configuration/corpus-connector.json", result)
    return int(result["data"])


def configure(client: OnyxClient) -> None:
    corpus_pair(client)
    providers = client.request("GET", "/admin/llm/provider")["providers"]
    provider = next((p for p in providers if p["name"] == "Aftercare Local"), None)
    payload = {
        "name": "Aftercare Local",
        "provider": "ollama_chat",
        "api_base": "http://10.0.2.2:11445",
        "api_key": None,
        "api_key_changed": True,
        "custom_config_changed": True,
        "keep_existing_models": True,
        "model_configurations": [
            {
                "name": "qwen2.5:7b",
                "is_visible": True,
                "supports_chat": True,
                "max_input_tokens": 8192,
                "supports_image_input": False,
                "supports_reasoning": False,
                "temperature_default": 0.0,
            }
        ],
    }
    if provider is not None:
        payload["id"] = provider["id"]
    route = "/admin/llm/provider" + ("?is_creation=true" if provider is None else "")
    result = client.request("PUT", route, payload)
    save_json(ROOT / "artifacts/configuration/provider.json", result)
    providers = client.request("GET", "/admin/llm/provider")["providers"]
    provider = next(p for p in providers if p["name"] == "Aftercare Local")
    client.request(
        "POST",
        "/admin/llm/default",
        {"provider_id": provider["id"], "model_name": "qwen2.5:7b"},
    )
    personas = client.request("GET", "/persona")
    existing = next((p for p in personas if p["name"] == "售后评测基线"), None)
    if existing is None:
        result = client.request(
            "POST",
            "/persona",
            {
                "name": "售后评测基线",
                "description": "模拟售后知识问答的原始基线配置。",
                "document_set_ids": [],
                "tool_ids": [1],
                "is_public": True,
                "system_prompt": "你是跨境电商售后客服助手。请查询内部知识库回答问题，并提供引用。使用中文。/no_think",
                "task_prompt": "",
                "datetime_aware": False,
            },
        )
        save_json(ROOT / "artifacts/configuration/baseline-agent.json", result)
    else:
        save_json(ROOT / "artifacts/configuration/baseline-agent.json", existing)
    print("Local provider and baseline agent configured.", flush=True)


def ingest(client: OnyxClient) -> None:
    pair_id = corpus_pair(client)
    manifest = json.loads((ROOT / "data/manifest.json").read_text())
    receipts = []
    for entry in manifest["documents"]:
        path = ROOT / entry["file"]
        if path.parent != ROOT / "data/knowledge":
            raise ValueError("Import outside the knowledge directory is forbidden")
        if hashlib.sha256(path.read_bytes()).hexdigest() != entry["sha256"]:
            raise ValueError(f"Corpus hash mismatch: {path}")
        started = time.perf_counter()
        response = client.request(
            "POST",
            "/onyx-api/ingestion",
            {
                "cc_pair_id": pair_id,
                "document": {
                    "id": entry["document_id"],
                    "source": "file",
                    "semantic_identifier": f"{entry['document_id']} · {entry['title']}",
                    "title": entry["title"],
                    "sections": [{"type": "text", "text": path.read_text()}],
                    "metadata": {
                        "region": entry["region"],
                        "version": entry["version"],
                        "effective_at": entry["effective_at"],
                        "type": entry["type"],
                        "fictional": "true",
                        "corpus": "aftercare-20261122",
                    },
                },
            },
        )
        receipts.append(
            {
                "document_id": entry["document_id"],
                "response": response,
                "elapsed_seconds": time.perf_counter() - started,
            }
        )
        save_json(ROOT / "artifacts/verification/import-receipts.json", receipts)
        print(entry["document_id"], "indexed", flush=True)
    indexed = client.request("GET", "/onyx-api/ingestion")
    save_json(ROOT / "artifacts/verification/indexed-documents.json", indexed)
    actual = {d["document_id"] for d in indexed}
    expected = {d["document_id"] for d in manifest["documents"]}
    if not expected <= actual:
        raise RuntimeError(f"Missing indexed documents: {expected - actual}")
    print(f"All {len(expected)} knowledge documents indexed.", flush=True)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["configure", "ingest"])
    args = parser.parse_args()
    client = OnyxClient()
    if args.action == "configure":
        configure(client)
    else:
        ingest(client)


if __name__ == "__main__":
    main()
