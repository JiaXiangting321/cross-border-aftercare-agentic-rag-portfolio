"""Compare unchanged 60-question regressions and audit native citations."""

import argparse
import hashlib
import json
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

from client import ROOT
from evaluate import read_jsonl


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--run", required=True)
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    if not args.run.replace("-", "").replace("_", "").isalnum():
        raise ValueError("Invalid run name")
    dataset = ROOT / "data/evaluation/test.jsonl"
    digest = hashlib.sha256(dataset.read_bytes()).hexdigest()
    questions = {row["question_id"]: row for row in read_jsonl(dataset)}
    runs = [
        "acceptance-final-test",
        "agentic-v1-original60-regression-20261130",
        args.run,
    ]
    reports = []
    for name in runs:
        folder = ROOT / "artifacts/evaluation" / name
        config = json.loads((folder / "config.json").read_text())
        summary = json.loads((folder / "summary.json").read_text())
        predictions = read_jsonl(folder / "predictions.jsonl")
        scores = {
            row["question_id"]: row for row in read_jsonl(folder / "scores.jsonl")
        }
        if config["dataset_sha256"] != digest or len(predictions) != 60:
            raise ValueError(
                "All comparison runs must use the same unchanged 60 questions"
            )
        if {row["question_id"] for row in predictions} != set(questions):
            raise ValueError("Regression question coverage differs")
        categories: dict[str, list[int]] = defaultdict(list)
        tools: Counter[str] = Counter()
        failures: list[dict[str, Any]] = []
        unresolved_citations = 0
        attempt_violations = 0
        tool_errors = 0
        fake_calls = 0
        for row in predictions:
            score = scores[row["question_id"]]["score"]
            response = row.get("response") or {}
            calls = response.get("tool_calls", [])
            tools.update(call["tool_name"] for call in calls)
            attempt_violations += len(calls) > 4
            fake_calls += "[Tool Call]" in row["answer"]
            tool_errors += sum(
                str(call.get("tool_result", "")).startswith("Tool failed with error:")
                for call in calls
            )
            retrieved = {
                doc["document_id"]
                for call in calls
                for doc in (call.get("search_docs") or [])
            }
            unresolved_citations += sum(
                cite["document_id"] not in retrieved
                for cite in response.get("citation_info", [])
            )
            if score is not None:
                category = questions[row["question_id"]]["category"]
                categories[category].append(score["correctness"])
            if score is None or score["correctness"] != 2:
                failures.append(
                    {"prediction": row, "judge": scores[row["question_id"]]}
                )
        reports.append(
            {
                "run": name,
                "quality": {k: v for k, v in summary.items() if k != "rows"},
                "categories": {
                    key: {
                        "count": len(values),
                        "mean_0_to_2": sum(values) / len(values),
                    }
                    for key, values in categories.items()
                },
                "tools": dict(tools),
                "tool_error_count": tool_errors,
                "citations_not_in_actual_tool_documents": unresolved_citations,
                "attempt_limit_violations": attempt_violations,
                "fake_tool_text_count": fake_calls,
                "failures": failures,
            }
        )
    result = {
        "dataset_sha256": digest,
        "sample_count": 60,
        "scope": "Previously exposed same-policy regression; not unseen accuracy. Original RAG used 7B; Agentic before/after use 14B. No single-variable causal claim. Judge prompt and gold unchanged.",
        "runs": reports,
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("x") as stream:
        stream.write(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    print(
        json.dumps(
            [
                {k: v for k, v in row.items() if k not in {"failures", "quality"}}
                for row in reports
            ],
            ensure_ascii=False,
        )
    )


if __name__ == "__main__":
    main()
