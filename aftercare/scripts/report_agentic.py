"""Summarize observed tool trajectories separately from model-judged quality."""

import argparse
import json
from collections import Counter
from pathlib import Path

from client import ROOT
from evaluate import read_jsonl


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--runs", nargs="+", required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    reports = []
    for name in args.runs:
        if not name.replace("-", "").replace("_", "").isalnum():
            raise ValueError("Invalid run name")
        folder = ROOT / "artifacts/evaluation" / name
        predictions = read_jsonl(folder / "predictions.jsonl")
        counter: Counter[str] = Counter()
        trajectory_rows = []
        for prediction in predictions:
            response = prediction.get("response") or {}
            calls = response.get("tool_calls", [])
            names = [call["tool_name"] for call in calls]
            counter.update(names)
            date_results = []
            for call in calls:
                if call["tool_name"] == "aftercare_date_interval":
                    try:
                        date_results.append(json.loads(call["tool_result"]))
                    except (TypeError, ValueError):
                        pass
            trajectory_rows.append(
                {
                    "question_id": prediction["question_id"],
                    "tools": names,
                    "search_calls": names.count("internal_search"),
                    "tool_error_count": sum(
                        str(call.get("tool_result", "")).startswith(
                            "Tool failed with error:"
                        )
                        for call in calls
                    ),
                    "date_results": date_results,
                    "no_tool": not calls,
                    "has_citations": bool(response.get("citation_info")),
                    "request_error": prediction.get("error"),
                    "fake_tool_text": "[Tool Call]" in prediction["answer"],
                }
            )
        summary = json.loads((folder / "summary.json").read_text())
        reports.append(
            {
                "run": name,
                "sample_count": len(predictions),
                "tool_calls": dict(counter),
                "multi_search_questions": sum(
                    row["search_calls"] > 1 for row in trajectory_rows
                ),
                "search_and_date_questions": sum(
                    "internal_search" in row["tools"]
                    and "aftercare_date_interval" in row["tools"]
                    for row in trajectory_rows
                ),
                "no_tool_questions": sum(row["no_tool"] for row in trajectory_rows),
                "tool_error_count": sum(
                    row["tool_error_count"] for row in trajectory_rows
                ),
                "fake_tool_text_count": sum(
                    row["fake_tool_text"] for row in trajectory_rows
                ),
                "attempt_limit_violations": sum(
                    len(row["tools"]) > 4 for row in trajectory_rows
                ),
                "quality": {
                    key: value for key, value in summary.items() if key != "rows"
                },
                "trajectories": trajectory_rows,
            }
        )
    report = {
        "runs": reports,
        "scope": "Actual native tool calls and automatic same-model quality scoring. Multi-search counts include rejected duplicate calls; they are not independent evidence acquisition successes.",
        "human_reviewed": False,
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("x") as stream:
        stream.write(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    print(
        json.dumps(
            [
                {
                    key: value
                    for key, value in run.items()
                    if key not in ("quality", "trajectories")
                }
                for run in reports
            ],
            ensure_ascii=False,
        )
    )


if __name__ == "__main__":
    main()
