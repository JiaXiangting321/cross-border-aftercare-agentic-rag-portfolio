"""Collect native adaptive-tool runs; reuse the separate frozen judge."""

import argparse
import hashlib
import json
import time
from pathlib import Path
from typing import Any

from client import ROOT, OnyxClient, save_json
from evaluate import append_jsonl, read_jsonl


def predict(
    name: str,
    agent_id: int,
    dataset_name: str = "dev.jsonl",
    split: str = "dev",
    model_id: int | None = None,
    runtime_name: str | None = None,
) -> None:
    folder = ROOT / "artifacts/evaluation" / name
    if folder.exists():
        raise ValueError("Use a new run name; never overwrite existing runs")
    if Path(dataset_name).name != dataset_name or not dataset_name.endswith(".jsonl"):
        raise ValueError("Dataset must be a JSONL filename within data/evaluation")
    runtime_name = runtime_name or (
        "agentic-runtime-final.json"
        if (ROOT / "config/agentic-runtime-final.json").exists()
        else "agentic-runtime.json"
    )
    if Path(runtime_name).name != runtime_name or not runtime_name.endswith(".json"):
        raise ValueError("Runtime must be a JSON filename within config")
    dataset = ROOT / "data/evaluation" / dataset_name
    questions = read_jsonl(dataset)
    client = OnyxClient()
    source = ROOT.parent / "backend/onyx/tools/tool_implementations/search"
    selected_model_id = (
        model_id
        or json.loads((ROOT / "config/agentic-agent.json").read_text())[
            "default_model_configuration_id"
        ]
    )
    providers = client.request("GET", "/admin/llm/provider")["providers"]
    provider, selected_model = next(
        (provider, model)
        for provider in providers
        for model in provider["model_configurations"]
        if model["id"] == selected_model_id
    )
    config = {
        "llm": {
            "default_text": {
                "model_name": selected_model["name"],
                "provider_name": provider["name"],
            }
        },
        "runtime": json.loads((ROOT / "config" / runtime_name).read_text()),
        "llm_override": {
            "model_configuration_id": selected_model_id,
            "temperature": 0,
        },
        "run": name,
        "split": split,
        "dataset_file": dataset.name,
        "sample_count": len(questions),
        "concurrency": 1,
        "retrieval_k": 5,
        "dataset_sha256": hashlib.sha256(dataset.read_bytes()).hexdigest(),
        "agent": client.request("GET", f"/persona/{agent_id}"),
        "search_settings": client.request(
            "GET", "/search-settings/get-current-search-settings"
        ),
        "forced_tool_id": None,
        "scope": (
            "Regression on previously exposed questions; not an unseen test or causal ablation"
        ),
        "latency_scope": "Full native chat HTTP through frontend proxy, including all adaptive tool rounds and generation; excludes login and judge",
        "tool_source_hashes": {
            path.name: hashlib.sha256(path.read_bytes()).hexdigest()
            for path in source.glob("aftercare_agentic*.py")
        },
    }
    save_json(folder / "config.json", config)
    for index, question in enumerate(questions):
        started = time.perf_counter()
        record: dict[str, Any] = {
            "question_id": question["question_id"],
            "question": question["question"],
            "document_ids": [],
            "answer": "",
            "response": None,
            "error": None,
        }
        try:
            response = client.request(
                "POST",
                "/chat/send-chat-message",
                {
                    "llm_override": config["llm_override"],
                    "message": question["question"],
                    "chat_session_info": {"persona_id": agent_id},
                    "stream": False,
                    "include_citations": True,
                },
                timeout=240,
            )
            record.update(
                response=response,
                answer=response["answer"],
                error=response.get("error_msg"),
                document_ids=list(
                    dict.fromkeys(
                        doc["document_id"] for doc in response["top_documents"]
                    )
                ),
            )
        except Exception as error:
            record["error"] = f"{type(error).__name__}: {error}"
        record["elapsed_seconds"] = time.perf_counter() - started
        append_jsonl(folder / "predictions.jsonl", record)
        print(
            name,
            index + 1,
            "/",
            len(questions),
            "FAILED" if record["error"] else "OK",
            flush=True,
        )


def probes(out: Path, agent_id: int) -> None:
    if out.exists():
        raise ValueError("Use a new probe directory")
    out.mkdir(parents=True)
    client = OnyxClient()
    cases = [
        ("missing", "商品坏了，可以退吗？", "clarification"),
        ("flow", "日本站自营订单的退货退款是在验收前还是验收后发起？", "search"),
        (
            "boundary30",
            "日本站自营台灯2026-10-12付款、2026-11-01签收，2026-12-01申请无理由退货，未使用且配件齐全，是否在常规退货窗口？请计算日期差。",
            "date",
        ),
        (
            "boundary31",
            "日本站自营台灯2026-10-12付款、2026-11-01签收，2026-12-02申请无理由退货，是否在常规退货窗口？请计算日期差。",
            "date",
        ),
        ("unknown", "加拿大站商品的无理由退货窗口是多少天？", "out_of_scope"),
        (
            "multihop",
            "日本站自营Aurora台灯A1，2026-01-05付款、2026-01-10签收，2026-11-20非人为故障；如果退货超期，还能怎样处理？需要收集什么证据？",
            "search",
        ),
    ]
    result = []
    for key, message, kind in cases:
        started = time.perf_counter()
        response = client.request(
            "POST",
            "/chat/send-chat-message",
            {
                "message": message,
                "chat_session_info": {"persona_id": agent_id},
                "stream": False,
                "include_citations": True,
            },
            timeout=240,
        )
        calls = response.get("tool_calls", [])
        save_json(out / f"{key}.json", response)
        names = [call.get("tool_name") for call in calls]
        checks = {
            "execution": not response.get("error_msg"),
            "tool_count_at_most_four": len(calls) <= 4,
            "no_fake_tool_text": "[Tool Call]" not in response["answer"],
        }
        if kind == "date":
            checks["used_search"] = "internal_search" in names
            checks["has_citations"] = bool(response.get("citation_info"))
            date_calls = [
                call
                for call in calls
                if call.get("tool_name") == "aftercare_date_interval"
            ]
            checks["used_date_tool"] = bool(date_calls)
            checks["date_result"] = any(
                f'"elapsed_days": {30 if key == "boundary30" else 31}' in str(call)
                for call in date_calls
            )
        elif kind == "search":
            checks["used_search"] = "internal_search" in names
            checks["has_citations"] = bool(response.get("citation_info"))
        elif kind == "clarification":
            checks["no_tool_before_clarification"] = not calls
            checks["asks_for_site"] = any(
                word in response["answer"] for word in ("站点", "地区", "国家")
            )
        result.append(
            {
                "case": key,
                "kind": kind,
                "elapsed_seconds": time.perf_counter() - started,
                "tools": names,
                "checks": checks,
                "answer": response["answer"],
                "scope": "Predefined smoke assertions, not a full semantic accuracy grade",
            }
        )
        print(key, names, checks, flush=True)
    save_json(
        out / "summary.json",
        {
            "agent_id": agent_id,
            "cases": result,
            "all_smoke_checks_passed": all(
                all(row["checks"].values()) for row in result
            ),
            "human_reviewed": False,
        },
    )


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["predict", "probe"])
    parser.add_argument("--agent-id", type=int, default=6)
    parser.add_argument("--run")
    parser.add_argument("--dataset", default="dev.jsonl")
    parser.add_argument("--split", default="dev", choices=["dev", "test"])
    parser.add_argument("--model-config-id", type=int)
    parser.add_argument("--runtime-config")
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    if args.action == "predict":
        if not args.run or not args.run.replace("-", "").replace("_", "").isalnum():
            raise ValueError("Provide a valid new run name")
        predict(
            args.run,
            args.agent_id,
            args.dataset,
            args.split,
            args.model_config_id,
            args.runtime_config,
        )
    else:
        if args.out is None:
            raise ValueError("Provide --out")
        probes(args.out, args.agent_id)


if __name__ == "__main__":
    main()
