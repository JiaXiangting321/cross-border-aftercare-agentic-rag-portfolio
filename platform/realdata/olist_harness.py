"""Run the existing Skill Runtime over a scoped historical order and freeze factual cases."""

import argparse
import json
import subprocess
import sys
from collections import Counter
from pathlib import Path

from common import sha256, timestamp, write_json
from olist import ID, ORIGIN, VIEWS, lookup, sql

PLATFORM = Path(__file__).resolve().parents[1]
for directory in ("next", "fifth"):
    sys.path.insert(0, str(PLATFORM / directory))
from runtime import Registry, Skill, TaskSpec, digest, execute

HISTORY_SHA = "bb4ffbd3f863a2cc7ef69367a851670641d8b9faace0068c02dd85dd5e2ea43a"
ARCHIVE_SHA = "967e41e04fc306fe604e2a693f488995a8b41e5047418f8a5c8e4abd6deca784"


def read_order(psql, folder, scope, view_names, question):
    if not ID.fullmatch(scope) or not view_names or set(view_names) - VIEWS.keys():
        raise ValueError("invalid authorized order or tool selection")

    def register(name):
        def view(_):
            try:
                return {name: lookup(psql, scope, scope, name)}
            except subprocess.TimeoutExpired as exc:
                raise TimeoutError(f"PostgreSQL timed out for {name}") from exc
            except subprocess.CalledProcessError as exc:
                raise ValueError(f"PostgreSQL query failed for {name}") from exc

        return Skill(f"olist_{name}", "1.0", (), (), (name,), view, tools=(f"olist_{name}",), parallel_read=True)

    registry = Registry([register(name) for name in sorted(set(view_names))])
    source = digest({"adapter": sha256(__file__), "sql": sha256(Path(__file__).with_name("olist.sql")),
                     "lookup": sha256(Path(__file__).with_name("olist.py"))})
    spec = TaskSpec(question, "olist-read", "none", ARCHIVE_SHA, source, None, "dynamic", registry.versions(),
                    tuple(registry.skills), 0, 0, facts=(("authorized_order", scope),),
                    goal="Retrieve approved factual fields from the historical Brazilian dataset",
                    constraints=("read_only", "scoped_order_only", "no_live_status", "no_five_site_policy_inference"),
                    evidence=("dataset", "view", "snapshot"), acceptance=("same_authorized_order",))
    return execute(spec, registry, folder)


CASES = {
    "delivery_fact": ("logistics", "这笔历史订单的签收日期是哪天？", "下单时预计哪天送到，实际有没有签收？"),
    "delivery_gap": ("logistics", "物流表里已经有签收时间了吗？", "查一下这笔订单的签收信息，没记录就直接告诉我。"),
    "payment_present": ("payments", "这单历史记录是用哪些方式付款的？", "这单有几条支付记录，用的什么支付方式？"),
    "payment_gap": ("payments", "有没有这笔历史订单的支付明细？", "没看到支付记录，历史数据库里有吗？"),
    "item_present": ("products", "这单里各商品是什么类别？", "帮我看看订单明细有哪些商品类别。"),
    "item_gap": ("products", "这笔订单有没有原始商品明细？", "系统能从历史订单查到具体商品吗？"),
    "order_status": ("order", "这笔订单最后记录的状态是什么？", "历史快照中这张单显示的状态是什么？"),
}


def freeze(psql, output, history):
    historical_hash = sha256(history)
    if historical_hash != HISTORY_SHA:
        raise ValueError("historical 300-case set changed")
    snapshot = json.loads(sql(psql, "SELECT to_jsonb(m) FROM olist.import_manifest m;"))
    if snapshot["archive_sha256"] != ARCHIVE_SHA:
        raise ValueError("case freeze requires the documented Olist snapshot")
    statement = """
      WITH candidates AS (
        SELECT o.id, o.status, o.delivered_at, o.estimated_delivery_at, c.grouping_id,
               CASE WHEN get_byte(decode(md5(c.grouping_id || ':portfolio-olist-2026-v1'),'hex'),0) < 128
                    THEN 'dev' ELSE 'test' END AS split,
               jsonb_build_object('count', p.records, 'methods', p.methods) AS pay,
               jsonb_build_object('count', i.records, 'categories', i.categories) AS item
        FROM olist.orders o JOIN olist.customers c ON o.customer_id=c.id
        CROSS JOIN LATERAL (SELECT count(*) AS records, coalesce(json_agg(DISTINCT method),'[]') AS methods
                           FROM olist.payments WHERE order_id=o.id) p
        CROSS JOIN LATERAL (SELECT count(*) AS records, coalesce(json_agg(DISTINCT x.category_pt),'[]') AS categories
                           FROM olist.items t JOIN olist.products x ON x.id=t.product_id WHERE t.order_id=o.id) i),
      cases AS (
        SELECT v.family, row_number() OVER (PARTITION BY c.split, v.family ORDER BY md5(c.id || ':sample-v1')) AS ordinal,
               split, id, grouping_id, v.truth
        FROM candidates c CROSS JOIN LATERAL (VALUES
          ('delivery_fact', delivered_at IS NOT NULL,
               jsonb_build_object('delivered_at', delivered_at, 'estimated_delivery_at', estimated_delivery_at)),
          ('delivery_gap', delivered_at IS NULL,
               jsonb_build_object('delivered_at', delivered_at, 'estimated_delivery_at', estimated_delivery_at)),
          ('payment_present', (pay->>'count')::int > 0, pay), ('payment_gap',(pay->>'count')::int = 0,pay),
          ('item_present', (item->>'count')::int > 0, item), ('item_gap',(item->>'count')::int = 0,item),
          ('order_status', true, jsonb_build_object('status',status))
        ) v(family, included, truth) WHERE v.included)
      SELECT coalesce(json_agg(cases ORDER BY split,family,ordinal),'[]') FROM cases WHERE ordinal <= 3;
    """
    records = json.loads(sql(psql, statement))
    output.mkdir(parents=True, exist_ok=False)
    groups, coverage, omitted = {}, Counter(), Counter()
    for record in records:
        group, split = record["grouping_id"], record["split"]
        if groups.setdefault(group, split) != split:
            raise ValueError("customer group crossed the split")
    for split in ("dev", "test"):
        queries, targets = [], []
        for row in records:
            if row["split"] != split:
                continue
            family = row["family"]
            view, dev, test = CASES[family]
            ident = f"{split}-{family}-{row['ordinal']}"
            queries.append({"id": ident, "question": dev if split == "dev" else test,
                            "family": family, "authorized_order": row["id"], "view": view,
                            "scope": "historical_Brazil_order_fact"})
            targets.append({"id": ident, "expected": row["truth"], "source": f"olist.{view}",
                            "provenance": "SQL snapshot gold; no model or historical agent answer"})
            coverage[f"{split}.{family}"] += 1
        write_json(output / f"{split}-inputs.json", queries)
        write_json(output / f"{split}-gold.local.json", targets)
        for family in CASES:
            if f"{split}.{family}" not in coverage:
                omitted[f"{split}.{family}"] += 1
    files = {file.name: sha256(file) for file in sorted(output.glob("*.json"))}
    manifest = {"dataset": ORIGIN, "created_at": timestamp(), "version": 1, "files": files,
                "official_archive_sha256": ARCHIVE_SHA, "historical_regression_sha256": historical_hash,
                "cases": len(records), "counts": dict(coverage), "missing_cells": list(omitted),
                "cross_split_customer_groups": 0, "annotation": "SQL-derived facts, project-authored scenario templates",
                "distribution": "local only; do not publish snapshot identifiers or individual records"}
    write_json(output / "manifest.json", manifest)
    return manifest


def evaluate(psql, frozen, output):
    manifest = json.loads((frozen / "manifest.json").read_text())
    for name, fingerprint in manifest["files"].items():
        if sha256(frozen / name) != fingerprint:
            raise ValueError("frozen input or gold changed")
    rows = []
    for split in ("dev", "test"):
        inputs = json.loads((frozen / f"{split}-inputs.json").read_text())
        gold = {item["id"]: item["expected"] for item in json.loads((frozen / f"{split}-gold.local.json").read_text())}
        for case in inputs:
            name, view = case["id"], case["view"]
            state = read_order(psql, output / name, case["authorized_order"], [view], case["question"])
            records = state["done"].get(f"olist_{view}", {}).get(view, {}).get("records", [])
            if state["status"] != "completed":
                actual = None
            elif view in {"logistics", "order"}:
                actual = {key: records[0].get(key) for key in gold[name]} if records else None
            elif view == "payments":
                actual = {"count": len(records), "methods": sorted({r["method"] for r in records})}
            else:
                actual = {"count": len(records), "categories": sorted({r["category_pt"] for r in records}, key=str)}
            expected = {key: sorted(value, key=str) if isinstance(value, list) else value for key, value in gold[name].items()}
            rows.append({"id": name, "split": split, "pass": actual == expected, "status": state["status"]})
    report = {"scope": "live PostgreSQL tool and Harness checks; known tool routes, no model inference",
              "results": rows, "passed": sum(entry["pass"] for entry in rows), "total": len(rows)}
    write_json(output / "results.json", report)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["freeze", "evaluate", "query"])
    parser.add_argument("output", type=Path)
    parser.add_argument("--psql", default="psql")
    parser.add_argument("--history", type=Path)
    parser.add_argument("--freeze", type=Path)
    parser.add_argument("--trusted-order")
    parser.add_argument("--views", nargs="+", default=list(VIEWS))
    parser.add_argument("--question", default="Load historical order facts")
    args = parser.parse_args()
    if args.action == "freeze" and args.history:
        summary = freeze(args.psql, args.output, args.history)
    elif args.action == "evaluate" and args.freeze:
        summary = evaluate(args.psql, args.freeze, args.output)
    elif args.action == "query" and args.trusted_order:
        summary = read_order(args.psql, args.output, args.trusted_order, args.views, args.question)
    else:
        parser.error("supply --history, --freeze, or --trusted-order for the chosen action")
    print(json.dumps(summary, ensure_ascii=False))


if __name__ == "__main__":
    main()
