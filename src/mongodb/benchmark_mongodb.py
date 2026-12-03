import time
import pymongo
from run_queries_mongodb import (
    DATE_JAN_2011, DATE_NOV_2011, DATE_DEC_2011,
    q1, q2, q3, q4, q5, q6, q7
)

client = pymongo.MongoClient("mongodb://localhost:27017/")
db = client["online_retail"]

QUERIES = [
    ("Q1", "invoices", q1),
    ("Q2", "products", q2),
    ("Q3", "orders", q3),
    ("Q4", "orders", q4),
    ("Q5", "orders", q5),
    ("Q6", "orders", q6),
    ("Q7", "countries", q7),
]

INDEXES = [
    # 1. Single-field B-tree indexes
    ("invoices", [("total_amount", -1)], {"name": "idx_invoices_total"}),
    ("products", [("stock", 1)], {"name": "idx_products_stock"}),
    # 2. Compound indexes (Equality -> Range / Sort)
    ("orders", [("canceled", 1), ("order_date", 1)], {"name": "idx_orders_canceled_date"}),
    ("orders", [("user_id", 1), ("order_date", -1)], {"name": "idx_orders_user_date"}),
    ("locations", [("country_id", 1), ("city", 1)], {"name": "idx_locations_country_city"}),
    # 3. Lookup / Foreign-key indexes
    ("order_lines", [("order_id", 1)], {"name": "idx_lines_order"}),
    ("invoices", [("order_id", 1)], {"name": "idx_invoices_order"}),
    ("users", [("location_id", 1)], {"name": "idx_users_location"}),
]


def drop_custom_indexes():
    for col, _, opts in INDEXES:
        existing = db[col].index_information()
        if opts["name"] in existing:
            db[col].drop_index(opts["name"])


def create_custom_indexes():
    for col, keys, opts in INDEXES:
        db[col].create_index(keys, **opts)


def measure_all():
    times = {}
    for name, col, pipeline in QUERIES:
        t0 = time.perf_counter()
        rows = list(db[col].aggregate(pipeline, allowDiskUse=True))
        ms = round((time.perf_counter() - t0) * 1000, 2)
        times[name] = (len(rows), ms)
    return times


def total_index_kb():
    total = 0
    for col in ["countries", "locations", "users", "products", "orders", "invoices", "order_lines"]:
        stats = db.command("collStats", col)
        total += stats.get("totalIndexSize", 0)
    return round(total / 1024, 2)


if __name__ == "__main__":
    drop_custom_indexes()
    kb_before = total_index_kb()
    before = measure_all()

    create_custom_indexes()
    kb_after = total_index_kb()
    after = measure_all()

    print(f"{'Query':<6}{'Rows':>6}{'Baseline (ms)':>16}{'Indexed (ms)':>15}{'Speedup':>10}")
    print("-" * 53)
    for name, _, _ in QUERIES:
        rows, t_base = before[name]
        _, t_idx = after[name]
        speedup = f"{t_base / t_idx:.2f}x" if t_idx > 0 else "-"
        print(f"{name:<6}{rows:>6}{t_base:>16.2f}{t_idx:>15.2f}{speedup:>10}")

    print(f"\nTotal index storage: {kb_before} KB -> {kb_after} KB (+{round(kb_after - kb_before, 2)} KB)")

    # drop_custom_indexes()
    client.close()