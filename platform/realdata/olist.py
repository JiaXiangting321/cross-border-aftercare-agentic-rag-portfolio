"""Import Olist into an isolated PostgreSQL database and query one allowed order."""

import argparse
import csv
import io
import json
import re
import shlex
import subprocess
import tempfile
from collections import Counter
from pathlib import Path
from zipfile import ZipFile

from common import fetch, sha256, timestamp, write_json


DATASET = "https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce"
API = "https://www.kaggle.com/api/v1/datasets"
SLUG = "olistbr/brazilian-ecommerce"
VERSION = 2  # Kaggle's current API release, distinct from older data-card notes.
LICENSE = "CC BY-NC-SA 4.0"
ORIGIN = "olist_historical_brazil"
ID = re.compile(r"[0-9a-f]{32}\Z")
FILES = {
    "customers": ("customer_id customer_unique_id customer_state", ""),
    "sellers": ("seller_id seller_state", ""),
    "products": ("product_id product_category_name product_weight_g product_length_cm product_height_cm product_width_cm", ""),
    "orders": ("order_id customer_id order_status order_purchase_timestamp order_approved_at order_delivered_carrier_date order_delivered_customer_date order_estimated_delivery_date", ""),
    "items": ("order_id order_item_id product_id seller_id shipping_limit_date price freight_value", "order_items"),
    "payments": ("order_id payment_sequential payment_type payment_installments payment_value", "order_payments"),
    "reviews": ("order_id review_score review_creation_date review_answer_timestamp", "order_reviews"),
}
SCHEMA = Path(__file__).with_name("olist.sql")


def download(folder):
    meta = fetch(f"{API}/view/{SLUG}", folder / "olist-source.json", 500_000, {"application/json"})
    release = json.loads((folder / "olist-source.json").read_text())
    if release["currentVersionNumber"] != VERSION or release["licenseName"] != LICENSE:
        raise ValueError("Olist release or license changed; explicitly review before importing")
    artifact = fetch(f"{API}/download/{SLUG}?datasetVersionNumber={VERSION}", folder / "olist.zip",
                     65_000_000, {"application/zip", "application/octet-stream"})
    with ZipFile(folder / "olist.zip") as source:
        if source.testzip() is not None:
            raise ValueError("Olist ZIP integrity check failed")
        artifact["members"] = {path.filename: {"bytes": path.file_size, "crc32": f"{path.CRC:08x}"}
                               for path in source.infolist()}
    write_json(folder / "olist-download.json", {"source": DATASET, "version": VERSION,
                                               "license": LICENSE, "metadata": meta, "archive": artifact})


def csv_rows(source, member):
    with source.open(member) as contents:
        yield from csv.DictReader(io.TextIOWrapper(contents, encoding="utf-8-sig", newline=""))


def psql_command(command):
    return [*shlex.split(command), "-X", "-qAt", "-v", "ON_ERROR_STOP=1"]


def sql(command, query):
    return subprocess.run(psql_command(command), input=query, text=True, capture_output=True,
                          timeout=120, check=True).stdout.strip()


def import_data(folder, command):
    archive = folder / "olist.zip"
    fingerprint = sha256(archive)
    downloaded = json.loads((folder / "olist-download.json").read_text())
    if downloaded["version"] != VERSION or downloaded["archive"]["sha256"] != fingerprint:
        raise ValueError("archive differs from the pinned download manifest")
    counts, missing = {}, Counter()
    with ZipFile(archive) as source, tempfile.TemporaryFile(mode="w+", encoding="utf-8", newline="") as script:
        if source.testzip() is not None or sum(x.file_size for x in source.infolist()) > 300_000_000:
            raise ValueError("unexpected Olist archive contents")
        categories = {row["product_category_name"]: row["product_category_name_english"]
                      for row in csv_rows(source, "product_category_name_translation.csv")}
        script.write("BEGIN;\nSELECT pg_advisory_xact_lock(520264201);\n" + SCHEMA.read_text() + "\n")
        script.write(f"""DO $$ BEGIN
            IF EXISTS(SELECT 1 FROM olist.import_manifest WHERE version <> {VERSION}
                      OR archive_sha256 <> '{fingerprint}') THEN
                RAISE EXCEPTION 'different snapshot: use a new database';
            END IF;
        END $$;
        SELECT NOT EXISTS(SELECT 1 FROM olist.import_manifest) AS import_required \\gset
        \\if :import_required
        \\else
        COMMIT;
        SELECT 'f';
        \\quit
        \\endif
        """)
        writer = csv.writer(script, lineterminator="\n")
        for table, (fields, filename) in FILES.items():
            counts[table] = 0
            script.write(f"COPY olist.{table} FROM STDIN WITH (FORMAT csv);\n")
            for number, row in enumerate(csv_rows(source, f"olist_{filename or table}_dataset.csv"), 1):
                values = [row[key] for key in fields.split()]
                if table == "products":
                    values.insert(2, categories.get(values[1], ""))
                if table == "reviews":
                    values.insert(0, str(number))
                missing.update(f"{table}.{pos}" for pos, value in enumerate(values) if not value)
                writer.writerow(values)
                counts[table] = number
            script.write("\\.\n")
        script.write(f"""INSERT INTO olist.import_manifest(key, version, archive_sha256)
            VALUES ('dataset', {VERSION}, '{fingerprint}');
            COMMIT;
            SELECT :'import_required';
        """)
        script.flush()
        script.seek(0)
        # libpq/psql is invoked directly. Shell metacharacters in the local command are not evaluated.
        result = subprocess.run(psql_command(command), stdin=script, text=True, capture_output=True, timeout=300)
        if result.returncode:
            raise RuntimeError(result.stderr)
    measures = [f"'{table}', (SELECT count(*) FROM olist.{table})" for table in FILES]
    measures.extend([
        "'customers_grouped', (SELECT count(DISTINCT grouping_id) FROM olist.customers)",
        "'without_items', (SELECT count(*) FROM olist.orders o WHERE NOT EXISTS (SELECT 1 FROM olist.items i WHERE i.order_id=o.id))",
        "'without_payment', (SELECT count(*) FROM olist.orders o WHERE NOT EXISTS (SELECT 1 FROM olist.payments p WHERE p.order_id=o.id))",
        "'without_review', (SELECT count(*) FROM olist.orders o WHERE NOT EXISTS (SELECT 1 FROM olist.reviews r WHERE r.order_id=o.id))",
        "'without_delivery_timestamp', (SELECT count(*) FROM olist.orders WHERE delivered_at IS NULL)",
        "'foreign_keys', (SELECT count(*) FROM pg_constraint WHERE contype='f' AND convalidated AND connamespace='olist'::regnamespace)",
        "'snapshot', (SELECT to_jsonb(m) FROM olist.import_manifest m)",
    ])
    actual = json.loads(sql(command, "SELECT jsonb_build_object(" + ",".join(measures) + ");"))
    if any(actual[table] != count for table, count in counts.items()) or actual["foreign_keys"] != 6:
        raise ValueError("PostgreSQL counts or foreign keys differ from import contract")
    return {"at": timestamp(), "imported": result.stdout.strip().endswith("t"), "archive_sha256": fingerprint,
            "source_rows": counts, "missing_source_columns_by_position": dict(missing), "database": actual,
            "excluded": ["review text", "postal codes", "precise geolocation", "seller/customer city"]}


VIEWS = {
    "order": "SELECT status, purchased_at, approved_at FROM olist.orders WHERE id = {id}",
    "logistics": "SELECT sent_to_carrier_at, delivered_at, estimated_delivery_at FROM olist.orders WHERE id = {id}",
    "payments": "SELECT sequence, method, installments, amount FROM olist.payments WHERE order_id = {id} ORDER BY sequence",
    "products": """SELECT i.line, p.category_pt, p.category_en, p.weight_g, p.length_cm, p.height_cm,
                    p.width_cm, i.amount, i.freight FROM olist.items i
                    JOIN olist.products p ON p.id = i.product_id WHERE i.order_id = {id} ORDER BY i.line""",
}


def lookup(command, allowed_order, requested_order, view):
    if not ID.fullmatch(requested_order) or requested_order != allowed_order:
        raise PermissionError("order does not match the authorized dataset record")
    # The only interpolated value is validated as exactly 32 lowercase hex characters.
    selection = VIEWS[view].format(id=f"'{requested_order}'")
    query = ("BEGIN READ ONLY; SET LOCAL statement_timeout='5s'; "
             f"SELECT json_build_object('exists', EXISTS(SELECT 1 FROM olist.orders WHERE id='{requested_order}'), "
             f"'records', COALESCE((SELECT json_agg(result) FROM ({selection}) result), '[]'::json)); COMMIT;")
    payload = json.loads(sql(command, query))
    return {"dataset": ORIGIN, "view": view, "state": ("found" if payload["records"] else
            "no_records" if payload["exists"] else "order_not_found"), "records": payload["records"]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["download", "import"])
    parser.add_argument("folder", type=Path)
    parser.add_argument("--psql", default="psql")
    parser.add_argument("--report", type=Path)
    args = parser.parse_args()
    if args.action == "download":
        download(args.folder)
    else:
        report = import_data(args.folder, args.psql)
        if args.report:
            write_json(args.report, report)
        print(json.dumps(report, ensure_ascii=False))


if __name__ == "__main__":
    main()
