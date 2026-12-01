"""Select a reproducible sample for a separate, explicitly non-human review."""

import random

from client import ROOT, save_json
from evaluate import read_jsonl


def main() -> None:
    questions = read_jsonl(ROOT / "data/evaluation/test.jsonl")
    chosen = {
        min(q["question_id"] for q in questions if q["category"] == category)
        for category in sorted({q["category"] for q in questions})
    }
    chosen.update(
        random.Random(20261122).sample(
            sorted(
                q["question_id"] for q in questions if q["question_id"] not in chosen
            ),
            3,
        )
    )
    runs = ["acceptance-baseline-test", "acceptance-final-test"]
    predictions = {
        run: {
            row["question_id"]: row
            for row in read_jsonl(
                ROOT / f"artifacts/evaluation/{run}/predictions.jsonl"
            )
        }
        for run in runs
    }
    scores = {
        run: {
            row["question_id"]: row
            for row in read_jsonl(ROOT / f"artifacts/evaluation/{run}/scores.jsonl")
        }
        for run in runs
    }
    sample = []
    for question in sorted(questions, key=lambda q: q["question_id"]):
        key = question["question_id"]
        if key not in chosen:
            continue
        sample.append(
            {
                "question": question,
                "runs": {
                    run: {
                        "answer": predictions[run][key]["answer"],
                        "citations": (predictions[run][key]["response"] or {}).get(
                            "citation_info", []
                        ),
                        "score": scores[run][key].get("score"),
                    }
                    for run in runs
                },
            }
        )
    save_json(
        ROOT / "artifacts/verification/agent-review-sample.json",
        {
            "method": "One lowest ID per category, then three seeded random remaining IDs",
            "seed": 20261122,
            "human_reviewed": False,
            "sample": sample,
        },
    )
    print("Selected", sorted(chosen))


if __name__ == "__main__":
    main()
