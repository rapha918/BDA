"""
Goal 4 (MongoDB, optimized model) - performance under concurrent access.

The same test as benchmarks/mysql_concurrency.py, so both can be compared:
several clients (threads, one session each) place orders at the same moment.
Every order is one transaction: decrease the stock of the product in
`products` and insert the order document (lines and invoice are embedded).

Scenarios (same names as in MySQL):
  uncontended            every client buys its own product (no conflicts)
  contended_stock_first  all clients buy the SAME product, stock updated first
  contended_lines_first  all clients buy the SAME product, order inserted first
  invoice_numbers        own products, but the order number is MAX(_id) + 1

MongoDB has no deadlocks: when two transactions write the same document,
the second one fails at once with a WriteConflict (error label
TransientTransactionError) and is retried. Those are counted as
write_conflicts. Duplicate keys (error 11000) are counted apart.

Needs the replica set (transactions):
  python src/mongodb_optimized/benchmark_concurrency_optimized.py
  python src/mongodb_optimized/benchmark_concurrency_optimized.py --clients 1 5 10 20 --repeat 3

Results: results/performance/mongodb_optimized_concurrency.json (+ _summary.md)
The test orders and products are removed at the end; the data is not changed.
"""
import argparse
import itertools
import json
import platform
import random
import statistics
import threading
import time
from datetime import datetime
from decimal import Decimal
from pathlib import Path

import pymongo
from bson.decimal128 import Decimal128
from pymongo.errors import PyMongoError

DB_NAME = "online_retail_optimized"
URI = "mongodb://localhost:27017/?replicaSet=rs0"

TEST_FROM = datetime(2027, 1, 1)            # every test order is dated from here on
ORDER_DATE = datetime(2027, 1, 1, 12, 0)
TEST_PRODUCT = "^CONC-"                      # test product codes start with CONC-
PRICE = Decimal("1.00")
UNIQUE_ID_START = 900_000_000                # test order ids that never collide with real ones
SCENARIOS = ["contended_lines_first", "contended_stock_first",
             "uncontended", "invoice_numbers"]


def find_project_root():
    for folder in Path(__file__).resolve().parents:
        if (folder / "data" / "processed").is_dir():
            return folder
    return Path.cwd()


ROOT = find_project_root()


# ----------------------------------------------------------------------
# Counters and statistics (same fields as the MySQL benchmark)
# ----------------------------------------------------------------------

def new_counters():
    return {"ok": 0, "rejected": 0, "gave_up": 0, "errors": 0, "retries": 0,
            "write_conflicts": 0, "duplicate_keys": 0,
            "latencies": [], "other_errors": {}, "fatal": None}


def merge(counter_list):
    out = new_counters()
    for c in counter_list:
        for k, v in c.items():
            if k == "latencies":
                out[k].extend(v)
            elif k == "other_errors":
                for e, n in v.items():
                    out[k][e] = out[k].get(e, 0) + n
            elif k == "fatal":
                out[k] = out[k] or v
            else:
                out[k] += v
    return out


def percentile(sorted_vals, p):
    if not sorted_vals:
        return None
    k = max(0, min(len(sorted_vals) - 1, int(round(p / 100 * (len(sorted_vals) - 1)))))
    return sorted_vals[k]


def lat_stats(latencies):
    v = sorted(latencies)
    ms = lambda x: None if x is None else round(x * 1000, 3)
    return {"p50_ms": ms(percentile(v, 50)), "p95_ms": ms(percentile(v, 95)),
            "max_ms": ms(v[-1] if v else None)}


# ----------------------------------------------------------------------
# One order = one transaction
# ----------------------------------------------------------------------

class NoStock(Exception):
    """The product does not have enough stock (like the CHECK error in MySQL)."""


def order_document(order_id, code, qty, user):
    total = PRICE * qty
    return {
        "_id": order_id,
        "order_date": ORDER_DATE,
        "canceled": False,
        "country": user["country"],
        "user": {"user_id": user["user_id"], "name": user["name"],
                 "location_id": user["location_id"]},
        "items": [{"stock_code": code, "description": "concurrency benchmark product",
                   "quantity": qty, "unit_price": Decimal128(PRICE)}],
        "invoice": {"code": str(order_id), "created_at": ORDER_DATE},
        "total_items": qty,
        "total_amount": Decimal128(total),
    }


def make_order_op(db, code, qty, user, stock_first, op_id, id_mode):
    products, orders = db["products"], db["orders"]

    def decrease_stock(session):
        # conditional update: only if there is enough stock (atomic on the document)
        res = products.update_one({"_id": code, "stock": {"$gte": qty}},
                                  {"$inc": {"stock": -qty}}, session=session)
        if res.modified_count != 1:
            raise NoStock()

    def op(session):
        if stock_first:
            decrease_stock(session)
        if id_mode == "max_plus_one":
            last = orders.find_one({}, sort=[("_id", pymongo.DESCENDING)],
                                   projection={"_id": 1}, session=session)
            order_id = 1 if last is None else last["_id"] + 1
        else:
            order_id = UNIQUE_ID_START + op_id
        orders.insert_one(order_document(order_id, code, qty, user), session=session)
        if not stock_first:
            decrease_stock(session)
    return op


def run_op(client, op, max_retries, c):
    """Runs one transaction with retries (like the MySQL benchmark). Returns the outcome."""
    t0 = time.perf_counter()
    attempt = 0
    while True:
        try:
            with client.start_session() as session:
                session.start_transaction()
                try:
                    op(session)
                    session.commit_transaction()
                except BaseException:
                    if session.in_transaction:
                        session.abort_transaction()
                    raise
            c["ok"] += 1
            c["latencies"].append(time.perf_counter() - t0)
            return "ok"
        except NoStock:
            c["rejected"] += 1
            return "rejected"
        except PyMongoError as e:
            code = getattr(e, "code", None)
            if code == 11000:
                c["duplicate_keys"] += 1
            elif e.has_error_label("TransientTransactionError") or code == 112:
                c["write_conflicts"] += 1
            else:
                key = str(code or type(e).__name__)
                c["errors"] += 1
                c["other_errors"][key] = c["other_errors"].get(key, 0) + 1
                return "error"
            if attempt < max_retries:
                attempt += 1
                c["retries"] += 1
                time.sleep(random.uniform(0, 0.002 * attempt))
                continue
            c["gave_up"] += 1
            return "gave_up"


def run_workers(clients, worker_fn):
    """One thread per client, all released together. Returns (counters, seconds)."""
    barrier = threading.Barrier(clients + 1)
    counters = [new_counters() for _ in range(clients)]

    def target(idx):
        try:
            barrier.wait(timeout=60)
            worker_fn(idx, counters[idx])
        except Exception as e:
            counters[idx]["fatal"] = f"{type(e).__name__}: {e}"

    threads = [threading.Thread(target=target, args=(i,), daemon=True) for i in range(clients)]
    for t in threads:
        t.start()
    barrier.wait(timeout=60)
    t0 = time.perf_counter()
    for t in threads:
        t.join()
    return counters, time.perf_counter() - t0


# ----------------------------------------------------------------------
# Set up / clean up / checks
# ----------------------------------------------------------------------

def setup_products(db, stocks):
    db["products"].insert_many([
        {"_id": code, "description": "concurrency benchmark product",
         "current_price": Decimal128(PRICE), "stock": stock}
        for code, stock in stocks.items()])


def cleanup(db):
    db["orders"].delete_many({"order_date": {"$gte": TEST_FROM}})
    db["products"].delete_many({"_id": {"$regex": TEST_PRODUCT}})


def fingerprint(db):
    stock = list(db["products"].aggregate([{"$group": {"_id": None, "s": {"$sum": "$stock"}}}]))
    return [db["orders"].count_documents({}), db["products"].count_documents({}),
            stock[0]["s"] if stock else 0]


def written(db):
    """What the test transactions left behind."""
    orders = db["orders"]
    test = {"order_date": {"$gte": TEST_FROM}}
    bad_totals = orders.count_documents({**test, "$expr": {
        "$ne": ["$total_items", {"$sum": "$items.quantity"}]}})
    stock = list(db["products"].aggregate([
        {"$match": {"_id": {"$regex": TEST_PRODUCT}}},
        {"$group": {"_id": None, "s": {"$sum": "$stock"}}}]))
    return {
        "orders": orders.count_documents(test),
        "bad_totals": bad_totals,
        "stock_left": stock[0]["s"] if stock else 0,
        "negative_stock": db["products"].count_documents(
            {"_id": {"$regex": TEST_PRODUCT}, "stock": {"$lt": 0}}),
    }


def result_row(clients, c, wall, extra):
    return {"clients": clients, "wall_s": round(wall, 3),
            "operations": c["ok"] + c["rejected"] + c["gave_up"] + c["errors"],
            "ok": c["ok"], "rejected": c["rejected"], "gave_up": c["gave_up"],
            "errors": c["errors"], "other_errors": c["other_errors"], "retries": c["retries"],
            "write_conflicts": c["write_conflicts"], "duplicate_keys": c["duplicate_keys"],
            "throughput_ops_s": round(c["ok"] / wall, 1) if wall else None,
            **lat_stats(c["latencies"]), **extra}


# ----------------------------------------------------------------------
# Scenarios
# ----------------------------------------------------------------------

def scenario_contended(a, ctx, clients, stock_first):
    db, client = ctx["db"], ctx["client"]
    code = "CONC-HOT"
    setup_products(db, {code: a.stock})
    attempts = a.attempts or 2 * a.stock
    counter, lock = itertools.count(), threading.Lock()

    def worker(idx, c):
        while True:
            with lock:
                n = next(counter)
            if n >= attempts:
                return
            run_op(client, make_order_op(db, code, 1, ctx["user"], stock_first, n, "unique"),
                   a.max_retries, c)

    counters, wall = run_workers(clients, worker)
    c = merge(counters)
    w = written(db)
    accounted = c["ok"] + c["rejected"] + c["gave_up"] + c["errors"] == attempts
    correct = (not c["fatal"] and accounted and w["negative_stock"] == 0
               and w["stock_left"] == a.stock - c["ok"]
               and w["orders"] == c["ok"] and w["bad_totals"] == 0)
    return result_row(clients, c, wall, {
        "attempts": attempts, "initial_stock": a.stock, "final_stock": w["stock_left"],
        "sold_out_exactly": c["ok"] == a.stock, "correct": bool(correct), "fatal": c["fatal"]})


def scenario_own_products(a, ctx, clients, id_mode):
    db, client = ctx["db"], ctx["client"]
    big = 10_000_000
    setup_products(db, {f"CONC-P{i}": big for i in range(clients)})
    ids, lock = itertools.count(), threading.Lock()

    def worker(idx, c):
        for _ in range(a.ops_per_client):
            with lock:
                n = next(ids)
            run_op(client, make_order_op(db, f"CONC-P{idx}", 1, ctx["user"], True, n, id_mode),
                   a.max_retries, c)

    counters, wall = run_workers(clients, worker)
    c = merge(counters)
    w = written(db)
    expected = clients * a.ops_per_client
    correct = (not c["fatal"] and c["ok"] + c["gave_up"] + c["errors"] == expected
               and w["orders"] == c["ok"] and w["stock_left"] == big * clients - c["ok"]
               and w["bad_totals"] == 0)
    return result_row(clients, c, wall, {"correct": bool(correct), "fatal": c["fatal"]})


# ----------------------------------------------------------------------
# Summary
# ----------------------------------------------------------------------

TITLES = {
    "contended_lines_first": "Contended product, order inserted before the stock update",
    "contended_stock_first": "Contended product, stock updated first",
    "uncontended": "Every client buys its own product",
    "invoice_numbers": "Own products, order number = highest + 1",
}


def med(rows, key):
    vals = [r[key] for r in rows if r.get(key) is not None]
    return statistics.median(vals) if vals else None


def write_summary(res, path):
    lines = ["# MongoDB (optimized model) concurrency summary", "",
             "Environment: " + json.dumps(res["environment"]), "",
             "Every number is the median over the repeats. 'correct' is true only if it was "
             "true in every repeat (no lost or duplicated orders, stock never negative, "
             "totals equal the lines).", ""]
    for name, by_clients in res["scenarios"].items():
        lines += [f"## {TITLES.get(name, name)}", "",
                  "| clients | ok | rejected (no stock) | ops/s | p50 ms | p95 ms | retries | "
                  "write conflicts | duplicate keys | gave up | correct |",
                  "|---|---|---|---|---|---|---|---|---|---|---|"]
        for clients, rows in by_clients.items():
            lines.append(
                f"| {clients} | {med(rows, 'ok')} | {med(rows, 'rejected')} | "
                f"{med(rows, 'throughput_ops_s')} | {med(rows, 'p50_ms')} | {med(rows, 'p95_ms')} | "
                f"{med(rows, 'retries')} | {med(rows, 'write_conflicts')} | "
                f"{med(rows, 'duplicate_keys')} | {med(rows, 'gave_up')} | "
                f"{'yes' if all(r['correct'] for r in rows) else 'no'} |")
        lines.append("")
    lines.append(f"Data unchanged at the end: **{res.get('data_unchanged')}**")
    path.write_text("\n".join(lines), encoding="utf-8")


# ----------------------------------------------------------------------
# Main
# ----------------------------------------------------------------------

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--scenarios", nargs="*", choices=SCENARIOS, default=SCENARIOS)
    ap.add_argument("--clients", type=int, nargs="*", default=[1, 5, 10, 20])
    ap.add_argument("--repeat", type=int, default=3)
    ap.add_argument("--stock", type=int, default=100, help="stock of the contended product")
    ap.add_argument("--attempts", type=int, default=0, help="orders tried on it (default 2 x stock)")
    ap.add_argument("--ops-per-client", type=int, default=50)
    ap.add_argument("--max-retries", type=int, default=5)
    ap.add_argument("--out", default=str(ROOT / "results" / "performance"))
    ap.add_argument("--seed", type=int, default=42)
    a = ap.parse_args()
    random.seed(a.seed)

    client = pymongo.MongoClient(URI, maxPoolSize=max(a.clients) + 5)
    db = client[DB_NAME]

    cleanup(db)
    before = fingerprint(db)
    one = db["orders"].find_one({"order_date": {"$lt": TEST_FROM}}, sort=[("_id", 1)])
    user = {**one["user"], "country": one["country"]}
    info = client.server_info()
    res = {"environment": {"mongodb": info.get("version"), "python": platform.python_version(),
                           "os": platform.platform(),
                           "date": datetime.now().isoformat(timespec="seconds"),
                           "clients": a.clients, "repeat": a.repeat, "stock": a.stock,
                           "ops_per_client": a.ops_per_client, "max_retries": a.max_retries},
           "scenarios": {}}
    ctx = {"client": client, "db": db, "user": user}

    try:
        for name in a.scenarios:
            print(f"\n=== {name}")
            res["scenarios"][name] = {}
            for clients in a.clients:
                rows = []
                for rep in range(a.repeat):
                    try:
                        if name == "contended_lines_first":
                            row = scenario_contended(a, ctx, clients, False)
                        elif name == "contended_stock_first":
                            row = scenario_contended(a, ctx, clients, True)
                        elif name == "uncontended":
                            row = scenario_own_products(a, ctx, clients, "unique")
                        else:
                            row = scenario_own_products(a, ctx, clients, "max_plus_one")
                    finally:
                        cleanup(db)
                    rows.append(row)
                    print(f"  {clients:>3} clients, run {rep + 1}: {row['ok']} ok, "
                          f"{row['rejected']} rejected, {row['throughput_ops_s']} ops/s, "
                          f"p95 {row['p95_ms']} ms, retries {row['retries']} "
                          f"(write conflicts {row['write_conflicts']}, "
                          f"dup keys {row['duplicate_keys']}), gave up {row['gave_up']}, "
                          f"correct {row['correct']}")
                    if row["fatal"] or row["errors"]:
                        print(f"     fatal: {row['fatal']}  other errors: {row['other_errors']}")
                res["scenarios"][name][clients] = rows
    finally:
        cleanup(db)
        res["data_unchanged"] = fingerprint(db) == before
        out = Path(a.out)
        out.mkdir(parents=True, exist_ok=True)
        (out / "mongodb_optimized_concurrency.json").write_text(
            json.dumps(res, indent=2, default=str), encoding="utf-8")
        write_summary(res, out / "mongodb_optimized_concurrency_summary.md")
        print(f"\nSaved {out}/mongodb_optimized_concurrency.json and "
              f"mongodb_optimized_concurrency_summary.md")
        print("Data unchanged:", res["data_unchanged"])
        client.close()


if __name__ == "__main__":
    main()