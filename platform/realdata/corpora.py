"""Aggregate customer-support language patterns without redistributing messages."""

import argparse
import csv
import gzip
import json
import re
import subprocess
from collections import Counter
from pathlib import Path

from common import fetch, sha256, timestamp, write_json

ABCD_PIN = "6b8700ce67c6b37b062dd7a60abc76d7ef832a97"
TWITTER_SAMPLE = "https://www.kaggle.com/api/v1/datasets/download/thoughtvector/customer-support-on-twitter/sample.csv"
TOPICS = {"shipment": r"\b(deliver\w*|track\w*|ship\w*|parcel)\b", "refund": r"\brefund\w*\b",
          "return_exchange": r"\b(return\w*|exchang\w*|replac\w*)\b", "payment": r"\b(pay\w*|charg\w*|card)\b",
          "identity": r"\b(account|email|verify|identif\w*|zip)\b", "order_reference": r"\border\s*(id|number|#)"}


def abcd_profile(checkout):
    ref = subprocess.check_output(["git", "-C", str(checkout), "rev-parse", "HEAD"], text=True).strip()
    if ref != ABCD_PIN:
        raise ValueError("ABCD source revision changed")
    path = checkout / "data/abcd_v1.1.json.gz"
    if "MIT License" not in (checkout / "LICENSE").read_text():
        raise ValueError("review ABCD license")
    with gzip.open(path, "rt", encoding="utf-8") as stream:
        corpus = json.load(stream)
    topics, speakers, count = Counter(), Counter(), {}
    for split, conversations in corpus.items():
        count[split] = len(conversations)
        for entry in conversations:
            scenario = entry["scenario"]
            topics[scenario["subflow"]] += 1
            speakers.update(turn[0] for turn in entry["delexed"] if isinstance(turn, list) and turn)
    return {"type": "crowdsourced_role_play", "version": "1.1", "commit": ref,
            "source": "https://github.com/asappresearch/abcd", "sha256": sha256(path),
            "license_file_sha256": sha256(checkout / "LICENSE"), "splits": count, "scenario_counts": dict(topics),
            "turn_roles": dict(speakers), "policy_gold": False}


def twitter_profile(path):
    topics, counts = Counter(), Counter()
    with path.open(newline="", encoding="utf-8-sig") as stream:
        for row in csv.DictReader(stream):
            counts["rows"] += 1
            if row["inbound"].lower() != "true":
                continue
            counts["inbound"] += 1
            user_message = row["text"]
            counts["inbound_question_marker"] += "?" in user_message
            topics.update(key for key, pattern in TOPICS.items() if re.search(pattern, user_message, re.I))
    if not counts["rows"]:
        raise ValueError("Twitter sample is empty")
    return {"type": "historical_customer_support_sample", "source": TWITTER_SAMPLE,
            "sha256": sha256(path), "bytes": path.stat().st_size, "counts": dict(counts),
            "inbound_keyword_document_counts": dict(topics), "policy_gold": False,
            "limitation": "keyword counts overlap; publisher's sample is not representative of the full corpus"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("abcd", type=Path)
    parser.add_argument("sample", type=Path)
    parser.add_argument("report", type=Path)
    parser.add_argument("--download-sample", action="store_true")
    args = parser.parse_args()
    if args.download_sample:
        fetch(TWITTER_SAMPLE, args.sample, 100_000, {"text/csv", "application/octet-stream"})
    report = {"at": timestamp(), "abcd": abcd_profile(args.abcd), "twitter": twitter_profile(args.sample),
              "use": "taxonomy and phrasing research; no reply text or identifiers written to report"}
    write_json(args.report, report)
    print(sum(report["abcd"]["splits"].values()), report["twitter"]["counts"], flush=True)


if __name__ == "__main__":
    main()
