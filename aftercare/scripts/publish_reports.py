"""Build the dashboard input only from actual run summaries."""

import hashlib
import json

from client import ROOT, save_json
from evaluate import read_jsonl


def main() -> None:
    runs = []
    folder = ROOT / "artifacts/evaluation"
    for summary_path in sorted(folder.glob("*/summary.json")):
        run_dir = summary_path.parent
        if "calibration" in run_dir.name:
            continue
        summary = json.loads(summary_path.read_text())
        config = json.loads((run_dir / "config.json").read_text())
        predictions = {
            r["question_id"]: r for r in read_jsonl(run_dir / "predictions.jsonl")
        }
        failures = []
        for row in summary["rows"]:
            if row["failed"] or row["correctness"] != 2:
                prediction = predictions[row["question_id"]]
                failures.append(
                    {
                        "question_id": row["question_id"],
                        "question": prediction["question"],
                        "answer": prediction["answer"],
                        "error_types": row["error_types"],
                        "reason": row["reason"],
                        "document_ids": prediction["document_ids"],
                    }
                )
        model = config["llm"]["default_text"]["model_name"]
        runs.append(
            {
                "run": summary["run"],
                "split": summary["split"],
                "model": model,
                "embedding_model": config["search_settings"]["model_name"],
                "sample_count": summary["sample_count"],
                "concurrency": summary["concurrency"],
                "completed_at": summary["completed_at"],
                "configuration_sha256": hashlib.sha256(
                    (run_dir / "config.json").read_bytes()
                ).hexdigest(),
                "metrics": {
                    key: value
                    for key, value in summary.items()
                    if isinstance(value, (int, float)) or value is None
                },
                "failures": failures[:8],
            }
        )
    runs.sort(key=lambda run: (run["split"] == "test", run["completed_at"]), reverse=True)
    save_json(
        folder / "reports.json",
        {
            "state": "ready" if runs else "pending",
            "human_reviewed": False,
            "runs": runs,
        },
    )
    print(f"Published {len(runs)} actual evaluation runs.")


if __name__ == "__main__":
    main()
