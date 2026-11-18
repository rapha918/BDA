import argparse
import json
import os
import sys
import time
from datetime import datetime
from pathlib import Path

import pandas as pd
import pymongo
from bson.decimal128 import Decimal128

BATCH = 5000   # same as load_mysql.py


# ----------------------------------------------------------------------
# Type conversion: CSV text -> the types required by the validators
# ----------------------------------------------------------------------

def to_int(v):
    return int(v)

def to_decimal(v):
    return Decimal128(v)          # from the text, so there are no rounding errors

def to_float_or_none(v):
    return float(v) if v != "" else None     # empty coordinates -> null

def to_date(v):
    return datetime.strptime(v, "%Y-%m-%d %H:%M:%S")


def to_bool(v):
    return v == "1"


# collection -> list of (csv column, document field, conversion)
TABLES = [
    ("countries", [("country_id", "_id", to_int),
                   ("name", "name", str)]),
    ("locations", [("location_id", "_id", to_int),
                   ("country_id", "country_id", to_int),
                   ("city", "city", str),
                   ("latitude", "latitude", to_float_or_none),
                   ("longitude", "longitude", to_float_or_none)]),
    ("users", [("user_id", "_id", to_int),
               ("name", "name", str),
               ("location_id", "location_id", to_int)]),
    ("products", [("stock_code", "_id", str),
                  ("description", "description", str),
                  ("stock", "stock", to_int)]),
    ("orders", [("order_id", "_id", to_int),
                ("user_id", "user_id", to_int),
                ("country_id", "country_id", to_int),
                ("order_date", "order_date", to_date),
                ("canceled", "canceled", to_bool),
                ("total_amount", "total_amount", to_decimal),
                ("total_items", "total_items", to_int)]),
    ("invoices", [("invoice_no", "_id", str),
                  ("order_id", "order_id", to_int),
                  ("invoice_date", "invoice_date", to_date),
                  ("total_amount", "total_amount", to_decimal)]),
    ("order_lines", [("line_id", "_id", to_int),
                     ("order_id", "order_id", to_int),
                     ("stock_code", "stock_code", str),
                     ("quantity", "quantity", to_int),
                     ("unit_price", "unit_price", to_decimal)]),
]


def load_collection(db, name, fields, csv_path):
    
    df = pd.read_csv(csv_path, dtype=str, keep_default_na=False)
    docs = [
        {field: convert(row[col]) for col, field, convert in fields}
        for row in df.to_dict("records")
    ]
    for i in range(0, len(docs), BATCH):
        db[name].insert_many(docs[i:i + BATCH], ordered=True)
    return len(docs)


# Consistency checks

def count_pipeline(collection, pipeline):
    result = list(collection.aggregate(pipeline + [{"$count": "n"}]))
    return result[0]["n"] if result else 0


def run_checks(db):
    order_ids = db["orders"].distinct("_id")
    canceled_ids = db["orders"].distinct("_id", {"canceled": True})

    # totals per order computed from the lines, then compared with the order
    lines_per_order = [
        {"$group": {"_id": "$order_id",
                    "t": {"$sum": {"$multiply": ["$quantity", "$unit_price"]}},
                    "q": {"$sum": "$quantity"}}},
        {"$lookup": {"from": "orders", "localField": "_id",
                     "foreignField": "_id", "as": "o"}},
        {"$unwind": "$o"},
    ]
    invoice_with_order = [
        {"$lookup": {"from": "orders", "localField": "order_id",
                     "foreignField": "_id", "as": "o"}},
        {"$unwind": "$o"},
    ]

    return {
        "orders.total_amount != SUM(lines)": count_pipeline(db["order_lines"], lines_per_order + [
            {"$match": {"$expr": {"$gt": [{"$abs": {"$subtract": ["$o.total_amount", "$t"]}}, 0.005]}}}]),
        "orders.total_items != SUM(quantity)": count_pipeline(db["order_lines"], lines_per_order + [
            {"$match": {"$expr": {"$ne": ["$o.total_items", "$q"]}}}]),
        "orders without lines": db["orders"].count_documents(
            {"_id": {"$nin": db["order_lines"].distinct("order_id")}}),
        "orders without invoice (1-to-1)": db["orders"].count_documents(
            {"_id": {"$nin": db["invoices"].distinct("order_id")}}),
        "invoice total/date != order": count_pipeline(db["invoices"], invoice_with_order + [
            {"$match": {"$expr": {"$or": [{"$ne": ["$total_amount", "$o.total_amount"]},
                                          {"$ne": ["$invoice_date", "$o.order_date"]}]}}}]),
        "canceled order with positive quantity": db["order_lines"].count_documents(
            {"order_id": {"$in": canceled_ids}, "quantity": {"$gt": 0}}),
        "non-canceled order with negative quantity": db["order_lines"].count_documents(
            {"order_id": {"$nin": canceled_ids}, "quantity": {"$lt": 0}}),
        "canceled flag != invoice_no starts with 'C'": count_pipeline(db["invoices"], invoice_with_order + [
            {"$match": {"$expr": {"$ne": ["$o.canceled",
                                          {"$regexMatch": {"input": "$_id", "regex": "^C"}}]}}}]),
        "users without location": db["users"].count_documents(
            {"location_id": {"$nin": db["locations"].distinct("_id")}}),
        "locations with coordinates out of range": db["locations"].count_documents(
            {"$or": [{"latitude": {"$gt": 90}}, {"latitude": {"$lt": -90}},
                     {"longitude": {"$gt": 180}}, {"longitude": {"$lt": -180}}]}),
        "orphan order_lines (FK sanity)": db["order_lines"].count_documents(
            {"order_id": {"$nin": order_ids}}),
    }


def run_info(db):
    return {
        "orders whose country differs from the user's location country": count_pipeline(db["orders"], [
            {"$lookup": {"from": "users", "localField": "user_id", "foreignField": "_id", "as": "u"}},
            {"$unwind": "$u"},
            {"$lookup": {"from": "locations", "localField": "u.location_id", "foreignField": "_id", "as": "l"}},
            {"$unwind": "$l"},
            {"$match": {"$expr": {"$ne": ["$country_id", "$l.country_id"]}}}]),
    }


# Fingerprint 

def to_number(v):
    return float(v.to_decimal()) if isinstance(v, Decimal128) else v


def run_fingerprint(db):
    lines = list(db["order_lines"].aggregate([
        {"$group": {"_id": None,
                    "amount": {"$sum": {"$multiply": ["$quantity", "$unit_price"]}},
                    "qty": {"$sum": "$quantity"}}}]))[0]
    orders = list(db["orders"].aggregate([
        {"$group": {"_id": None,
                    "total": {"$sum": "$total_amount"},
                    "min_date": {"$min": "$order_date"},
                    "max_date": {"$max": "$order_date"}}}]))[0]

    return {
        "sum_line_amount": round(to_number(lines["amount"]), 2),
        "sum_quantity": float(lines["qty"]),
        "sum_order_total_amount": round(to_number(orders["total"]), 2),
        "canceled_orders": float(db["orders"].count_documents({"canceled": True})),
        "distinct_products_sold": len(db["order_lines"].distinct("stock_code")),
        "locations_with_users": len(db["users"].distinct("location_id")),
        "distinct_active_users": len(db["orders"].distinct("user_id")),
        "min_order_date": orders["min_date"].strftime("%Y-%m-%d %H:%M:%S"),
        "max_order_date": orders["max_date"].strftime("%Y-%m-%d %H:%M:%S"),
    }


def compare_with_mysql(fingerprint, mysql_json):
    if not mysql_json.exists():
        print(f"\n(no {mysql_json} found: run load_mysql.py to compare)")
        return None
    mysql_fp = json.loads(mysql_json.read_text())["fingerprint"]
    print(f"\nComparison with MySQL ({mysql_json})")
    all_equal = True
    for k, v in fingerprint.items():
        m = mysql_fp.get(k)
        if isinstance(v, (int, float)) and isinstance(m, (int, float)):
            equal = abs(v - m) < 0.005
        else:
            equal = str(v) == str(m)
        all_equal &= equal
        print(f"  {'OK ' if equal else 'DIFF'} {k}: mongodb={v}  mysql={m}")
    return all_equal


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data-dir", default="data/processed")
    ap.add_argument("--results-dir", default="results")
    a = ap.parse_args()

    client = pymongo.MongoClient(os.getenv("MONGO_URI", "mongodb://localhost:27017/"))
    db = client[os.getenv("MONGO_DATABASE", "online_retail")]

    # the collections (with the validators) must exist
    missing = [name for name, _ in TABLES if name not in db.list_collection_names()]
    if missing:
        print(f"Missing collections {missing}: run create_mongodb_collections.py first.")
        sys.exit(1)

    # empty the collections (keeps the validators and the indexes)
    for name, _ in TABLES:
        db[name].delete_many({})

    # load
    timings, loaded = {}, {}
    total0 = time.perf_counter()
    for name, fields in TABLES:
        csv_path = Path(a.data_dir) / f"{name}.csv"
        t = time.perf_counter()
        loaded[name] = load_collection(db, name, fields, csv_path)
        timings[name] = round(time.perf_counter() - t, 3)
        print(f"  {name:<12} {loaded[name]:>7} docs  {timings[name]:>8.3f}s")
    total = round(time.perf_counter() - total0, 3)
    print(f"Total load time (insert_many): {total}s")

    # verify
    ok = True
    counts = {}
    print("\nDocument counts (CSV vs MongoDB)")
    for name, _ in TABLES:
        csv_rows = len(pd.read_csv(Path(a.data_dir) / f"{name}.csv", dtype=str))
        db_docs = db[name].count_documents({})
        counts[name] = db_docs
        flag = "OK" if csv_rows == db_docs else "MISMATCH"
        ok &= csv_rows == db_docs
        print(f"  {name:<12} csv={csv_rows:<7} mongodb={db_docs:<7} {flag}")

    print("\nConsistency checks (0 violations expected)")
    for name, v in run_checks(db).items():
        ok &= v == 0
        print(f"  {'OK ' if v == 0 else 'FAIL'} {name}: {v}")

    for name, v in run_info(db).items():
        print(f"  INFO {name}: {v}")

    fingerprint = run_fingerprint(db)
    print("\nFingerprint (compare with MySQL):")
    for k, v in fingerprint.items():
        print(f"  {k}: {v}")

    same_as_mysql = compare_with_mysql(fingerprint, Path(a.results_dir) / "mysql_load_insert.json")
    client.close()

    # save
    Path(a.results_dir).mkdir(exist_ok=True)
    out = Path(a.results_dir) / "mongodb_load_insert_many.json"
    out.write_text(json.dumps({
        "method": "insert_many", "batch_size": BATCH,
        "load_seconds_per_table": timings, "load_seconds_total": total,
        "row_counts": counts, "fingerprint": fingerprint,
        "all_checks_passed": bool(ok), "fingerprint_equal_to_mysql": same_as_mysql,
    }, indent=2))
    print(f"\nSaved {out}")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()