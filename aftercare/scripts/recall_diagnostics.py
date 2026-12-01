"""Compare retrieved ranks against frozen evidence without modifying scores."""

import argparse
import json
import statistics

from client import ROOT, save_json
from evaluate import read_jsonl


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("run")
    args = parser.parse_args()
    if not args.run.replace("-", "").replace("_", "").isalnum():
        raise ValueError("Invalid run name")
    folder = ROOT / "artifacts/evaluation" / args.run
    config = json.loads((folder / "config.json").read_text())
    questions = {
        row["question_id"]: row
        for row in read_jsonl(
            ROOT
            / "data/evaluation"
            / config.get("dataset_file", f"{config['split']}.jsonl")
        )
    }
    rows = []
    for prediction in read_jsonl(folder / "predictions.jsonl"):
        question = questions[prediction["question_id"]]
        if question["should_clarify_or_abstain"]:
            continue
        gold = set(question["expected_doc_ids"])
        ids = prediction["document_ids"]
        rows.append(
            {
                "question_id": question["question_id"],
                "category": question["category"],
                "recall_at_5": len(gold & set(ids[:5])) / len(gold),
                "recall_at_10": len(gold & set(ids[:10])) / len(gold),
                "candidate_pool_recall": len(gold & set(ids)) / len(gold),
                "all_evidence_in_top_5": gold <= set(ids[:5]),
                "candidate_document_count": len(ids),
                "top_5": ids[:5],
                "missing_evidence_at_5": sorted(gold - set(ids[:5])),
            }
        )
    save_json(
        folder / "retrieval-diagnostics.json",
        {
            "run": args.run,
            "dataset_file": config.get("dataset_file", config["split"] + ".jsonl"),
            "answerable_count": len(rows),
            "recall_at_5": statistics.mean(row["recall_at_5"] for row in rows),
            "recall_at_10": statistics.mean(row["recall_at_10"] for row in rows),
            "candidate_pool_recall": statistics.mean(
                row["candidate_pool_recall"] for row in rows
            ),
            "all_evidence_at_5_rate": statistics.mean(
                row["all_evidence_in_top_5"] for row in rows
            ),
            "mean_candidate_count": statistics.mean(
                row["candidate_document_count"] for row in rows
            ),
            "by_category": {
                category: {
                    "count": len(selected),
                    "recall_at_5": statistics.mean(
                        row["recall_at_5"] for row in selected
                    ),
                }
                for category in sorted({row["category"] for row in rows})
                for selected in [[row for row in rows if row["category"] == category]]
            },
            "rows": rows,
        },
    )
    print("Saved retrieval diagnostics for", args.run)


if __name__ == "__main__":
    main()
