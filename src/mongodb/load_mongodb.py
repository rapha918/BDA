import json
import time
from datetime import datetime
from pathlib import Path

import pandas as pd
import pymongo
from bson.decimal128 import Decimal128

# Configurações principais
MONGO_URI = "mongodb://localhost:27017/"
DB_NAME = "online_retail"
DATA_DIR = Path("data/processed")
RESULTS_FILE = Path("results/mongodb_load_insert_many.json")
BATCH_SIZE = 5000

# Funções de conversão de tipos (CSV -> BSON)
to_int = int
to_decimal = Decimal128
to_float = lambda v: float(v) if v != "" else None
to_date = lambda v: datetime.strptime(v, "%Y-%m-%d %H:%M:%S")
to_bool = lambda v: v == "1"

# Mapeamento: coleção -> (coluna_csv, campo_mongo, conversão)
TABLES = {
    "countries": [
        ("country_id", "_id", to_int),
        ("name", "name", str),
    ],
    "locations": [
        ("location_id", "_id", to_int),
        ("country_id", "country_id", to_int),
        ("city", "city", str),
        ("latitude", "latitude", to_float),
        ("longitude", "longitude", to_float),
    ],
    "users": [
        ("user_id", "_id", to_int),
        ("name", "name", str),
        ("location_id", "location_id", to_int),
    ],
    "products": [
        ("stock_code", "_id", str),
        ("description", "description", str),
        ("current_price", "current_price", to_decimal),
        ("stock", "stock", to_int),
    ],
    "orders": [
        ("order_id", "_id", to_int),
        ("user_id", "user_id", to_int),
        ("country_id", "country_id", to_int),
        ("order_date", "order_date", to_date),
        ("canceled", "canceled", to_bool),
        ("total_amount", "total_amount", to_decimal),
        ("total_items", "total_items", to_int),
    ],
    "invoices": [
        ("invoice_no", "_id", str),
        ("order_id", "order_id", to_int),
        ("invoice_date", "invoice_date", to_date),
        ("total_amount", "total_amount", to_decimal),
    ],
    "order_lines": [
        ("line_id", "_id", to_int),
        ("order_id", "order_id", to_int),
        ("stock_code", "stock_code", str),
        ("quantity", "quantity", to_int),
        ("unit_price", "unit_price", to_decimal),
    ],
}


def load_collection(db, name, fields):
    df = pd.read_csv(DATA_DIR / f"{name}.csv", dtype=str, keep_default_na=False)
    docs = [
        {field: conv(row[col]) for col, field, conv in fields}
        for row in df.to_dict("records")
    ]

    db[name].delete_many({})  # limpa dados antigos mantendo validadores e índices
    for i in range(0, len(docs), BATCH_SIZE):
        db[name].insert_many(docs[i:i + BATCH_SIZE])

    return len(df), db[name].count_documents({})


def compute_fingerprint(db):
    lines = list(db["order_lines"].aggregate([
        {"$group": {
            "_id": None,
            "amount": {"$sum": {"$multiply": ["$quantity", "$unit_price"]}},
            "qty": {"$sum": "$quantity"},
        }}
    ]))[0]

    orders = list(db["orders"].aggregate([
        {"$group": {
            "_id": None,
            "total": {"$sum": "$total_amount"},
            "min_date": {"$min": "$order_date"},
            "max_date": {"$max": "$order_date"},
        }}
    ]))[0]

    return {
        "sum_line_amount": round(float(lines["amount"].to_decimal()), 2),
        "sum_quantity": float(lines["qty"]),
        "sum_order_total_amount": round(float(orders["total"].to_decimal()), 2),
        "canceled_orders": float(db["orders"].count_documents({"canceled": True})),
        "distinct_products_sold": len(db["order_lines"].distinct("stock_code")),
        "locations_with_users": len(db["users"].distinct("location_id")),
        "distinct_active_users": len(db["orders"].distinct("user_id")),
        "min_order_date": orders["min_date"].strftime("%Y-%m-%d %H:%M:%S"),
        "max_order_date": orders["max_date"].strftime("%Y-%m-%d %H:%M:%S"),
    }


def main():
    client = pymongo.MongoClient(MONGO_URI)
    db = client[DB_NAME]

    timings = {}
    counts = {}
    all_ok = True

    t_total = time.perf_counter()
    for name, fields in TABLES.items():
        t0 = time.perf_counter()
        csv_rows, db_docs = load_collection(db, name, fields)
        timings[name] = round(time.perf_counter() - t0, 3)
        counts[name] = db_docs

        status = "OK" if csv_rows == db_docs else "MISMATCH"
        all_ok &= (csv_rows == db_docs)
        print(f"{name:<12} | csv={csv_rows:<7} mongo={db_docs:<7} | {timings[name]:>6.3f}s | {status}")

    total_time = round(time.perf_counter() - t_total, 3)
    print(f"\nTotal load time: {total_time}s")

    fingerprint = compute_fingerprint(db)
    client.close()

    # Guardar resultados no mesmo formato para o compare_loads.py
    RESULTS_FILE.parent.mkdir(exist_ok=True)
    RESULTS_FILE.write_text(json.dumps({
        "method": "insert_many",
        "batch_size": BATCH_SIZE,
        "load_seconds_per_table": timings,
        "load_seconds_total": total_time,
        "row_counts": counts,
        "fingerprint": fingerprint,
        "all_checks_passed": all_ok,
    }, indent=2))
    print(f"Saved {RESULTS_FILE}")


if __name__ == "__main__":
    main()