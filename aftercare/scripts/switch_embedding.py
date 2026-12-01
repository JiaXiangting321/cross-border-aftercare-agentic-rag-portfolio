"""Request a distinct Onyx index and wait for the native re-embedding port."""

import argparse
import json
import time
import urllib.error
from uuid import uuid4

from client import ROOT, OnyxClient, save_json

MODELS = {
    "granite": {
        "model_name": "ibm-granite/granite-embedding-97m-multilingual-r2",
        "model_dim": 384,
        "query_prefix": "",
        "passage_prefix": "",
    },
    "eg2": {
        "model_name": "google/embeddinggemma-2",
        "model_dim": 768,
        "query_prefix": "task: search result | query: ",
        "passage_prefix": "title: none | text: ",
    },
}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("model", choices=MODELS)
    parser.add_argument("--timeout", type=int, default=900)
    args = parser.parse_args()
    client = OnyxClient()
    target = MODELS[args.model]
    current = client.request("GET", "/search-settings/get-current-search-settings")
    log = {"before": current, "target": target, "polls": []}
    if current["model_name"] != target["model_name"]:
        payload = {
            **target,
            "normalize": True,
            "provider_type": None,
            "api_key": None,
            "api_url": None,
            "index_name": f"aftercare_{args.model}_{uuid4().hex[:12]}",
            "multipass_indexing": False,
            "vector_quantization": "none",
            "enable_contextual_rag": False,
            "switchover_type": "reindex",
            "acknowledged_wont_port_cc_pair_ids": [],
        }
        try:
            log["creation"] = client.request(
                "POST", "/search-settings/set-new-search-settings", payload
            )
        except urllib.error.HTTPError as error:
            raise RuntimeError(
                f"Index creation rejected ({error.code}): {error.read().decode()}"
            ) from error
    deadline = time.monotonic() + args.timeout
    while time.monotonic() < deadline:
        current = client.request("GET", "/search-settings/get-current-search-settings")
        progress = client.request("GET", "/search-settings/reindex-progress")
        log["polls"].append({"model": current["model_name"], "progress": progress})
        save_json(ROOT / f"artifacts/verification/index-switch-{args.model}.json", log)
        print(json.dumps(log["polls"][-1], ensure_ascii=False), flush=True)
        if current["model_name"] == target["model_name"]:
            for key, value in target.items():
                if current[key] != value:
                    raise RuntimeError(f"Embedding contract mismatch: {key}")
            if current["normalize"] is not True:
                raise RuntimeError("Expected normalized embeddings")
            if (
                log["before"]["model_name"] != current["model_name"]
                and log["before"]["index_name"] == current["index_name"]
            ):
                raise RuntimeError("Embedding models must not share an index")
            expected = {
                document["document_id"]
                for document in json.loads((ROOT / "data/manifest.json").read_text())[
                    "documents"
                ]
            }
            # Empty admin searches sample ten chunks, rather than list the index.
            ids = set()
            for document_id in sorted(expected):
                indexed = client.request(
                    "POST", "/admin/search", {"query": document_id, "filters": {}}
                )
                ids.update(document["document_id"] for document in indexed["documents"])
            if not expected <= ids:
                print(
                    f"Waiting for all knowledge documents: {len(expected & ids)}/{len(expected)}",
                    flush=True,
                )
                time.sleep(3)
                continue
            log["after"] = current
            log["verified_document_ids"] = sorted(ids)
            save_json(
                ROOT / f"artifacts/verification/index-switch-{args.model}.json", log
            )
            print(
                f"Verified {len(expected)} business documents in the {target['model_dim']}-dimensional index."
            )
            return
        time.sleep(3)
    raise TimeoutError(
        "Index switch has not completed; see recorded progress and preserve the previous index"
    )


if __name__ == "__main__":
    main()
