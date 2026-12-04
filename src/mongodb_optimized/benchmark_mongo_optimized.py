"""
Goal 4 (MongoDB, optimized model: orders with embedded items, user and invoice) - indexes, execution plans and query times.

  python src/mongodb_optimized/benchmark_mongo_optimized.py

For each query (Q1-Q7), before and after creating the indexes:
  1. explain("executionStats"): the execution plan (COLLSCAN / IXSCAN, indexes
     used, documents and keys examined). It also runs the query once, so the
     timed run below does not start with a cold cache, in both phases.
  2. one timed run.
Results: results/performance/mongodb_optimized_benchmark.json
Plans:   results/performance/mongodb_optimized_plans/baseline_qN.json and indexed_qN.json
"""
import json
import time
from datetime import datetime
from pathlib import Path

import pymongo
from bson import json_util

from queries import q1, q2, q3, q4, q5, q6, q7

DB_NAME = "online_retail_optimized"
client = pymongo.MongoClient("mongodb://localhost:27017/")
db = client[DB_NAME]


def find_project_root():
    for folder in Path(__file__).resolve().parents:
        if (folder / "data" / "processed").is_dir():
            return folder
    return Path.cwd()


ROOT = find_project_root()
OUT = ROOT / "results" / "performance"
PLANS = OUT / "mongodb_optimized_plans"
RESULTS_FILE = OUT / "mongodb_optimized_benchmark.json"

COLLECTIONS = ["countries", "locations", "users", "products", "orders"]

QUERIES = [
    ("Q1", "orders", q1),
    ("Q2", "products", q2),
    ("Q3", "orders", q3),
    ("Q4", "orders", q4),
    ("Q5", "orders", q5),
    ("Q6", "orders", q6),
    ("Q7", "countries", q7),
]

# (collection, keys, name, why)
INDEXES = [
    ("orders", [("total_amount", -1)], "idx_orders_total",
     "Q1: MAX(total_amount) is read from the end of the index."),
    ("products", [("stock", 1)], "idx_products_stock",
     "Q2: stock < 1500, already sorted by stock."),
    ("orders", [("order_date", 1)], "idx_orders_date",
     "Date ranges (the compound index below covers the same queries)."),
    ("countries", [("name", 1)], "idx_countries_name",
     "Q7: country by name (31 documents, so a scan is just as fast)."),
    ("orders", [("canceled", 1), ("order_date", 1)], "idx_orders_canceled_date",
     "Q3, Q5, Q6: canceled = false (equality) and a date range."),
    ("orders", [("user.user_id", 1)], "idx_orders_user",
     "Index on an embedded field: orders of a user (also used by UPDATE 3, location copy)."),
    ("orders", [("items.stock_code", 1)], "idx_orders_items_stock_code",
     "Multikey index (array items): orders that contain a product."),
    ("users", [("location_id", 1)], "idx_users_location",
     "Q7: $lookup locations -> users."),
    ("locations", [("country_id", 1)], "idx_locations_country",
     "Q7: $lookup of the locations of a country."),
]


# ----------------------------------------------------------------------
# Indexes
# ----------------------------------------------------------------------

def list_indexes():
    return {col: list(db[col].index_information().keys()) for col in COLLECTIONS}


def drop_custom_indexes():
    for col, _, name, _ in INDEXES:
        if name in db[col].index_information():
            db[col].drop_index(name)


def create_custom_indexes():
    for col, keys, name, _ in INDEXES:
        db[col].create_index(keys, name=name)


def index_size_kb():
    total = 0
    for col in COLLECTIONS:
        total += db.command("collStats", col).get("totalIndexSize", 0)
    return round(total / 1024, 2)


# ----------------------------------------------------------------------
# Execution plans
# ----------------------------------------------------------------------

def explain(collection, pipeline):
    return db.command(
        "explain",
        {"aggregate": collection, "pipeline": pipeline, "cursor": {}, "allowDiskUse": True},
        verbosity="executionStats",
    )


def plan_summary(plan):
    """The main facts of a plan: scan type, indexes used, documents and keys examined."""
    found = {"stages": set(), "indexes": set(), "docs_examined": 0,
             "keys_examined": 0, "collection_scans": 0}

    def walk(x):
        if isinstance(x, dict):
            if isinstance(x.get("stage"), str):
                found["stages"].add(x["stage"])
            if isinstance(x.get("indexName"), str):
                found["indexes"].add(x["indexName"])
            for name in x.get("indexesUsed", []) or []:
                found["indexes"].add(name)
            for key, field in [("totalDocsExamined", "docs_examined"),
                               ("totalKeysExamined", "keys_examined"),
                               ("collectionScans", "collection_scans")]:
                if isinstance(x.get(key), (int, float)):
                    found[field] += x[key]
            for key, v in x.items():
                if key not in ("rejectedPlans", "allPlansExecution"):   # plans not used
                    walk(v)
        elif isinstance(x, list):
            for v in x:
                walk(v)

    walk(plan)
    return {
        "scan": ("COLLSCAN" if "COLLSCAN" in found["stages"] else "")
                + ("+" if {"COLLSCAN", "IXSCAN"} <= found["stages"] else "")
                + ("IXSCAN" if "IXSCAN" in found["stages"] else ""),
        "indexes_used": sorted(found["indexes"]),
        "docs_examined": int(found["docs_examined"]),
        "keys_examined": int(found["keys_examined"]),
        "collection_scans": int(found["collection_scans"]),
    }


# ----------------------------------------------------------------------
# Measure all queries (explain + one timed run)
# ----------------------------------------------------------------------

def measure_all(tag):
    PLANS.mkdir(parents=True, exist_ok=True)
    results = {}
    for name, col, pipeline in QUERIES:
        plan = explain(col, pipeline)
        (PLANS / f"{tag}_{name.lower()}.json").write_text(
            json_util.dumps(plan, indent=2), encoding="utf-8")

        t0 = time.perf_counter()
        rows = list(db[col].aggregate(pipeline, allowDiskUse=True))
        ms = round((time.perf_counter() - t0) * 1000, 2)

        results[name] = {"rows": len(rows), "ms": ms, "plan": plan_summary(plan)}
        p = results[name]["plan"]
        print(f"  {tag:<8} {name}: {ms:>10.2f} ms  rows={len(rows):<4} "
              f"{p['scan'] or '-':<15} docs={p['docs_examined']:<8} keys={p['keys_examined']}")
    return results


if __name__ == "__main__":
    drop_custom_indexes()
    automatic_indexes = list_indexes()
    kb_before = index_size_kb()

    print("Baseline (automatic indexes only):")
    before = measure_all("baseline")

    create_custom_indexes()
    kb_after = index_size_kb()

    print("\nIndexed:")
    after = measure_all("indexed")

    print(f"\n{'Query':<6}{'Rows':>6}{'Baseline (ms)':>16}{'Indexed (ms)':>15}{'Speedup':>10}")
    print("-" * 53)
    for name, _, _ in QUERIES:
        t_base, t_idx = before[name]["ms"], after[name]["ms"]
        speedup = f"{t_base / t_idx:.2f}x" if t_idx > 0 else "-"
        print(f"{name:<6}{before[name]['rows']:>6}{t_base:>16.2f}{t_idx:>15.2f}{speedup:>10}")
    print(f"\nTotal index storage: {kb_before} KB -> {kb_after} KB (+{round(kb_after - kb_before, 2)} KB)")

    OUT.mkdir(parents=True, exist_ok=True)
    RESULTS_FILE.write_text(json.dumps({
        "database": DB_NAME,
        "mongodb": client.server_info().get("version"),
        "date": datetime.now().isoformat(timespec="seconds"),
        "method": "explain(executionStats) + 1 timed run per query and phase",
        "automatic_indexes": automatic_indexes,
        "indexes_added": [{"collection": c, "keys": k, "name": n, "why": w} for c, k, n, w in INDEXES],
        "index_storage_kb": {"baseline": kb_before, "indexed": kb_after},
        "baseline": before,
        "indexed": after,
    }, indent=2), encoding="utf-8")
    print(f"Saved {RESULTS_FILE} and the plans in {PLANS}")

    # the indexes are kept for the next scripts (queries / transactions)
    client.close()
