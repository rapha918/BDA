"""
Goal 4 (MySQL part) - performance under concurrent access.

Several clients (threads, one MySQL connection each) run the same kind of
transaction at the same moment. For every scenario and number of clients it
reports throughput, latency (median / 95th percentile), conflicts (deadlocks,
lock timeouts, duplicate keys), retries and whether the final data is correct.


Usage:
  python performance/mysql_concurrency.py
  python performance/mysql_concurrency.py --clients 1 10 50 --repeat 5
  python performance/mysql_concurrency.py --scenarios contended_lines_first contended_stock_first
"""
import argparse
import itertools
import json
import os
import platform
import random
import statistics
import sys
import threading
import time
from datetime import datetime
from decimal import Decimal
from pathlib import Path

HERE = Path(__file__).resolve().parent
# project root = first parent folder that contains sql/mysql_schema.sql
ROOT = next((p for p in [HERE, *HERE.parents]
             if (p / "sql" / "mysql_schema.sql").exists()), HERE.parent)

for _d in (ROOT / "queries", ROOT / "src" / "mysql", ROOT / "src"):
    if _d.exists():
        sys.path.insert(0, str(_d))

from load_mysql import connect             
from run_queries_mysql import read_queries   

DB = os.getenv("MYSQL_DATABASE", "online_retail")
TEST_FROM = "2027-01-01 00:00:00"     # every test order is dated from here on
ORDER_DATE = "2027-01-01 12:00:00"
TEST_PRODUCT = "CONC-%"
PRICE = Decimal("1.00")
RETRY = {1213: "deadlocks", 1205: "lock_timeouts", 1062: "duplicate_keys"}
SCENARIOS = ["contended_lines_first", "contended_stock_first",
             "uncontended", "invoice_numbers", "readwrite"]

INS_ORDER = ("INSERT INTO orders (user_id, country_id, order_date, canceled, "
             "total_amount, total_items) VALUES (%s, %s, %s, 0, %s, %s)")
INS_LINE = ("INSERT INTO order_lines (order_id, stock_code, quantity, unit_price) "
            "VALUES (%s, %s, %s, %s)")
UPD_STOCK = "UPDATE products SET stock = stock - %s WHERE stock_code = %s"
INS_INVOICE = ("INSERT INTO invoices (invoice_no, order_id, invoice_date, total_amount) "
               "VALUES (%s, %s, %s, %s)")
NEXT_INVOICE = ("SELECT MAX(CAST(invoice_no AS UNSIGNED)) + 1 FROM invoices "
                "WHERE invoice_no REGEXP '^[0-9]+$'")
PROBE = ("SELECT COUNT(*) FROM orders o "
         "LEFT JOIN order_lines l ON l.order_id = o.order_id "
         "LEFT JOIN invoices i ON i.order_id = o.order_id "
         "WHERE o.order_date >= %s AND (l.line_id IS NULL OR i.invoice_no IS NULL)")


#  helpers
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


def new_counters():
    return {"ok": 0, "rejected": 0, "gave_up": 0, "errors": 0, "retries": 0,
            "deadlocks": 0, "lock_timeouts": 0, "duplicate_keys": 0,
            "probe_violations": 0, "latencies": [], "other_errors": {}, "fatal": None}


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


def scalar(cur, sql, params=None):
    cur.execute(sql, params)
    v = cur.fetchone()[0]
    return 0 if v is None else v


def run_op(conn, cur, op, max_retries, c):
    """Run one transaction function with retries. Returns the outcome."""
    t0 = time.perf_counter()
    attempt = 0
    while True:
        try:
            op(conn, cur)
            c["ok"] += 1
            c["latencies"].append(time.perf_counter() - t0)
            return "ok"
        except Exception as e:                 
            try:
                conn.rollback()
            except Exception:                    
                pass
            errno = getattr(e, "errno", None)
            if errno == 3819:                        # CHECK (stock >= 0): not enough stock
                c["rejected"] += 1
                return "rejected"
            if errno in RETRY:
                c[RETRY[errno]] += 1
                if attempt < max_retries:
                    attempt += 1
                    c["retries"] += 1
                    time.sleep(random.uniform(0, 0.002 * attempt))
                    continue
                c["gave_up"] += 1
                return "gave_up"
            key = str(errno or type(e).__name__)
            c["errors"] += 1
            c["other_errors"][key] = c["other_errors"].get(key, 0) + 1
            return "error"


def make_order_op(code, qty, user_id, country_id, stock_first, op_id, invoice_mode, run_tag):
    """One transaction: order + line + stock update + invoice."""
    def op(conn, cur):
        conn.start_transaction()
        total = PRICE * qty
        if stock_first:
            cur.execute(UPD_STOCK, (qty, code))
        cur.execute(INS_ORDER, (user_id, country_id, ORDER_DATE, total, qty))
        order_id = cur.lastrowid
        cur.execute(INS_LINE, (order_id, code, qty, PRICE))
        if not stock_first:
            cur.execute(UPD_STOCK, (qty, code))
        if invoice_mode == "max_plus_one":
            cur.execute(NEXT_INVOICE)
            invoice_no = str(cur.fetchone()[0] or 1)
        else:
            invoice_no = f"CONC-{run_tag}-{op_id}"      # unique, never collides
        cur.execute(INS_INVOICE, (invoice_no, order_id, ORDER_DATE, total))
        conn.commit()
    return op


def run_workers(a, roles, worker_fn, shared, duration=None):
    """
    Start one thread and one connection per role, release them together with a
    barrier and wait for all. Returns (list of counters per client, seconds).
    """
    n = len(roles)

    def start():
        if duration:
            shared["t_end"] = time.perf_counter() + duration

    barrier = threading.Barrier(n + 1, action=start)
    counters = [new_counters() for _ in range(n)]

    def target(idx):
        c = counters[idx]
        conn = None
        try:
            conn = connect(database=DB)
            cur = conn.cursor()
            cur.execute("SET SESSION innodb_lock_wait_timeout = %s", (a.lock_timeout,))
            if roles[idx] == "reader":
                conn.autocommit = True
            barrier.wait(timeout=60)
            worker_fn(idx, roles[idx], conn, cur, c, shared)
        except threading.BrokenBarrierError:
            c["fatal"] = "barrier broken (a client could not connect)"
        except Exception as e:                     
            c["fatal"] = f"{type(e).__name__}: {e}"
            try:
                barrier.abort()
            except Exception:                     
                pass
        finally:
            if conn is not None:
                try:
                    conn.close()
                except Exception:              
                    pass

    threads = [threading.Thread(target=target, args=(i,), daemon=True) for i in range(n)]
    for t in threads:
        t.start()
    try:
        barrier.wait(timeout=60)
    except threading.BrokenBarrierError:
        pass
    t0 = time.perf_counter()
    for t in threads:
        t.join()
    return counters, time.perf_counter() - t0


#  data set up / clean up
def setup_products(cur, conn, stocks):
    for code, stock in stocks.items():
        cur.execute("INSERT INTO products (stock_code, description, current_price, stock) "
                    "VALUES (%s, %s, %s, %s)", (code, "concurrency benchmark product", PRICE, stock))
    conn.commit()


def cleanup(cur, conn):
    cur.execute("DELETE l FROM order_lines l JOIN orders o ON o.order_id = l.order_id "
                "WHERE o.order_date >= %s", (TEST_FROM,))
    cur.execute("DELETE i FROM invoices i JOIN orders o ON o.order_id = i.order_id "
                "WHERE o.order_date >= %s", (TEST_FROM,))
    cur.execute("DELETE FROM orders WHERE order_date >= %s", (TEST_FROM,))
    cur.execute("DELETE FROM products WHERE stock_code LIKE %s", (TEST_PRODUCT,))
    conn.commit()


def fingerprint(cur):
    cur.execute("SELECT (SELECT COUNT(*) FROM orders), (SELECT COUNT(*) FROM order_lines), "
                "(SELECT COUNT(*) FROM invoices), "
                "(SELECT COUNT(*) FROM products), (SELECT COALESCE(SUM(stock), 0) FROM products)")
    return [str(x) for x in cur.fetchone()]


def written(cur):
    """What the test transactions left behind."""
    return {
        "orders": scalar(cur, "SELECT COUNT(*) FROM orders WHERE order_date >= %s", (TEST_FROM,)),
        "lines": scalar(cur, "SELECT COUNT(*) FROM order_lines l JOIN orders o ON "
                             "o.order_id = l.order_id WHERE o.order_date >= %s", (TEST_FROM,)),
        "invoices": scalar(cur, "SELECT COUNT(*) FROM invoices i JOIN orders o ON "
                                "o.order_id = i.order_id WHERE o.order_date >= %s", (TEST_FROM,)),
        "bad_totals": scalar(
            cur, "SELECT COUNT(*) FROM (SELECT o.order_id FROM orders o JOIN order_lines l "
                 "ON l.order_id = o.order_id WHERE o.order_date >= %s GROUP BY o.order_id, "
                 "o.total_amount HAVING o.total_amount <> SUM(l.quantity * l.unit_price)) x",
            (TEST_FROM,)),
        "stock_left": int(scalar(cur, "SELECT COALESCE(SUM(stock), 0) FROM products "
                                      "WHERE stock_code LIKE %s", (TEST_PRODUCT,))),
        "negative_stock": scalar(cur, "SELECT COUNT(*) FROM products WHERE stock_code LIKE %s "
                                      "AND stock < 0", (TEST_PRODUCT,)),
    }


def result_row(clients, c, wall, extra):
    done = c["ok"] + c["rejected"] + c["gave_up"] + c["errors"]
    return {"clients": clients, "wall_s": round(wall, 3), "operations": done,
            "ok": c["ok"], "rejected": c["rejected"], "gave_up": c["gave_up"],
            "errors": c["errors"], "other_errors": c["other_errors"], "retries": c["retries"],
            "deadlocks": c["deadlocks"], "lock_timeouts": c["lock_timeouts"],
            "duplicate_keys": c["duplicate_keys"],
            "throughput_ops_s": round(c["ok"] / wall, 1) if wall else None,
            **lat_stats(c["latencies"]), **extra}


#  scenarios
def scenario_contended(a, ctx, clients, stock_first):
    code = "CONC-HOT"
    admin, cur = ctx["admin"], ctx["cur"]
    setup_products(cur, admin, {code: a.stock})
    attempts = a.attempts or 2 * a.stock
    counter, lock = itertools.count(), threading.Lock()
    tag = f"{random.randrange(1000):03d}"

    def worker(idx, role, conn, cur_, c, shared):
        while True:
            with lock:
                n = next(counter)
            if n >= attempts:
                return
            run_op(conn, cur_, make_order_op(code, 1, ctx["user"], ctx["country"], stock_first,
                                             n, "unique", tag), a.max_retries, c)

    counters, wall = run_workers(a, ["writer"] * clients, worker, {})
    c = merge(counters)
    w = written(cur)
    accounted = c["ok"] + c["rejected"] + c["gave_up"] + c["errors"] == attempts
    correct = (not c["fatal"] and accounted and w["negative_stock"] == 0
               and w["stock_left"] == a.stock - c["ok"]
               and w["orders"] == w["lines"] == w["invoices"] == c["ok"] and w["bad_totals"] == 0)
    return result_row(clients, c, wall, {
        "attempts": attempts, "initial_stock": a.stock, "final_stock": w["stock_left"],
        "sold_out_exactly": c["ok"] == a.stock, "correct": bool(correct), "fatal": c["fatal"]})


def scenario_own_products(a, ctx, clients, invoice_mode):
    admin, cur = ctx["admin"], ctx["cur"]
    big = 10_000_000
    setup_products(cur, admin, {f"CONC-P{i}": big for i in range(clients)})
    ids = itertools.count()
    lock = threading.Lock()
    tag = f"{random.randrange(1000):03d}"

    def worker(idx, role, conn, cur_, c, shared):
        for _ in range(a.ops_per_client):
            with lock:
                n = next(ids)
            run_op(conn, cur_, make_order_op(f"CONC-P{idx}", 1, ctx["user"], ctx["country"],
                                             True, n, invoice_mode, tag), a.max_retries, c)

    counters, wall = run_workers(a, ["writer"] * clients, worker, {})
    c = merge(counters)
    w = written(cur)
    expected = clients * a.ops_per_client
    correct = (not c["fatal"] and c["ok"] + c["gave_up"] + c["errors"] == expected
               and w["orders"] == w["lines"] == w["invoices"] == c["ok"]
               and w["stock_left"] == big * clients - c["ok"] and w["bad_totals"] == 0)
    return result_row(clients, c, wall, {"correct": bool(correct), "fatal": c["fatal"]})


def scenario_readwrite(a, ctx, clients, reader_sql):
    """writers = clients, readers = --readers. Three phases of --duration seconds."""
    admin, cur = ctx["admin"], ctx["cur"]
    setup_products(cur, admin, {f"CONC-P{i}": 10_000_000 for i in range(clients)})
    ids, lock = itertools.count(), threading.Lock()
    tag = f"{random.randrange(1000):03d}"

    def worker(idx, role, conn, cur_, c, shared):
        if role == "writer":
            while time.perf_counter() < shared["t_end"]:
                with lock:
                    n = next(ids)
                run_op(conn, cur_, make_order_op(f"CONC-P{idx}", 1, ctx["user"], ctx["country"],
                                                 True, n, "unique", tag), a.max_retries, c)
        else:
            while time.perf_counter() < shared["t_end"]:
                t = time.perf_counter()
                cur_.execute(reader_sql)
                cur_.fetchall()
                c["latencies"].append(time.perf_counter() - t)
                c["ok"] += 1
                cur_.execute(PROBE, (TEST_FROM,))
                c["probe_violations"] += cur_.fetchone()[0]

    phases = {}
    for name, writers, readers in (("readers_alone", 0, a.readers), ("writers_alone", clients, 0),
                                   ("mixed", clients, a.readers)):
        roles = ["writer"] * writers + ["reader"] * readers
        counters, wall = run_workers(a, roles, worker, {}, duration=a.duration)
        wr = merge([c for c, r in zip(counters, roles) if r == "writer"])
        rd = merge([c for c, r in zip(counters, roles) if r == "reader"])
        phases[name] = {"wall_s": round(wall, 2), "writer_ops_s": round(wr["ok"] / wall, 1),
                        "reader_queries_s": round(rd["ok"] / wall, 2), **{
                            "reader_" + k: v for k, v in lat_stats(rd["latencies"]).items()},
                        "writer_p50_ms": lat_stats(wr["latencies"])["p50_ms"],
                        "writer_p95_ms": lat_stats(wr["latencies"])["p95_ms"],
                        "probe_violations": rd["probe_violations"], "writer_ok": wr["ok"],
                        "retries": wr["retries"], "deadlocks": wr["deadlocks"],
                        "lock_timeouts": wr["lock_timeouts"], "gave_up": wr["gave_up"],
                        "errors": wr["errors"] + rd["errors"],
                        "fatal": wr["fatal"] or rd["fatal"]}
    w = written(cur)
    total_ok = sum(p["writer_ok"] for p in phases.values())
    violations = sum(p["probe_violations"] for p in phases.values())
    correct = (all(not p["fatal"] for p in phases.values()) and violations == 0
               and w["orders"] == w["lines"] == w["invoices"] == total_ok and w["bad_totals"] == 0)
    m, ra, wa = phases["mixed"], phases["readers_alone"], phases["writers_alone"]
    return {"clients": clients, "readers": a.readers, "phases": phases,
            "writer_ops_s_alone": wa["writer_ops_s"], "writer_ops_s_mixed": m["writer_ops_s"],
            "reader_p50_ms_alone": ra["reader_p50_ms"], "reader_p50_ms_mixed": m["reader_p50_ms"],
            "reader_p95_ms_alone": ra["reader_p95_ms"], "reader_p95_ms_mixed": m["reader_p95_ms"],
            "probe_violations": violations, "deadlocks": sum(p["deadlocks"] for p in phases.values()),
            "retries": sum(p["retries"] for p in phases.values()), "correct": bool(correct)}


#  summary
def med(rows, key):
    vals = [r[key] for r in rows if r.get(key) is not None]
    return round(statistics.median(vals), 2) if vals else None


def fmt(v):
    if v is None:
        return "-"
    if isinstance(v, float):
        return f"{v:.2f}" if abs(v) < 10 else f"{v:.1f}"
    return str(v)


def write_summary(res, path):
    L = ["# MySQL concurrency summary", "",
         f"Environment: {json.dumps(res['environment'])}", "",
         "Every number is the median over the repeats. 'correct' is true only if it was true in "
         "every repeat (no lost or duplicated orders, stock never negative, totals equal the lines).", ""]
    titles = {"contended_lines_first": "Contended product, line inserted before the stock update (Goal 3 order)",
              "contended_stock_first": "Contended product, stock updated first",
              "uncontended": "Every client buys its own product",
              "invoice_numbers": "Own products, invoice number = highest + 1"}
    for name, by_clients in res["scenarios"].items():
        L += [f"## {titles.get(name, name)}" if name != "readwrite"
              else "## Readers and writers", ""]
        if name == "readwrite":
            L += ["| writers | readers | writers alone ops/s | writers with readers ops/s | "
                  "reader p50 alone ms | reader p50 with writers ms | reader p95 alone ms | "
                  "reader p95 with writers ms | probe violations | correct |",
                  "|---|---|---|---|---|---|---|---|---|---|"]
            for clients, rows in by_clients.items():
                L.append(f"| {clients} | {rows[0]['readers']} | {fmt(med(rows, 'writer_ops_s_alone'))} | "
                         f"{fmt(med(rows, 'writer_ops_s_mixed'))} | {fmt(med(rows, 'reader_p50_ms_alone'))} | "
                         f"{fmt(med(rows, 'reader_p50_ms_mixed'))} | {fmt(med(rows, 'reader_p95_ms_alone'))} | "
                         f"{fmt(med(rows, 'reader_p95_ms_mixed'))} | {sum(r['probe_violations'] for r in rows)} | "
                         f"{'yes' if all(r['correct'] for r in rows) else '**NO**'} |")
        else:
            extra = name.startswith("contended")
            L += ["| clients | ok | rejected (no stock) | ops/s | p50 ms | p95 ms | retries | deadlocks | "
                  "lock timeouts | duplicate keys | gave up |" + (" sold out exactly |" if extra else "")
                  + " correct |",
                  "|" + "---|" * (11 + (1 if extra else 0) + 1)]
            for clients, rows in by_clients.items():
                line = (f"| {clients} | {fmt(med(rows, 'ok'))} | {fmt(med(rows, 'rejected'))} | "
                        f"{fmt(med(rows, 'throughput_ops_s'))} | {fmt(med(rows, 'p50_ms'))} | "
                        f"{fmt(med(rows, 'p95_ms'))} | {fmt(med(rows, 'retries'))} | "
                        f"{fmt(med(rows, 'deadlocks'))} | {fmt(med(rows, 'lock_timeouts'))} | "
                        f"{fmt(med(rows, 'duplicate_keys'))} | {fmt(med(rows, 'gave_up'))} |")
                if extra:
                    line += f" {'yes' if all(r['sold_out_exactly'] for r in rows) else 'no'} |"
                line += f" {'yes' if all(r['correct'] for r in rows) else '**NO**'} |"
                L.append(line)
        L.append("")
    L.append(f"Data unchanged at the end: **{res['data_unchanged']}**")
    Path(path).write_text("\n".join(L) + "\n", encoding="utf-8")


#  main
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--scenarios", nargs="*", choices=SCENARIOS, default=SCENARIOS)
    ap.add_argument("--clients", type=int, nargs="*", default=[1, 5, 10, 20])
    ap.add_argument("--repeat", type=int, default=3)
    ap.add_argument("--stock", type=int, default=100, help="stock of the contended product")
    ap.add_argument("--attempts", type=int, default=0, help="orders tried on it (default 2 x stock)")
    ap.add_argument("--ops-per-client", type=int, default=50)
    ap.add_argument("--duration", type=float, default=5.0, help="seconds per readwrite phase")
    ap.add_argument("--readers", type=int, default=2)
    ap.add_argument("--reader-query", type=int, default=5, help="query number from the queries file")
    ap.add_argument("--max-retries", type=int, default=5)
    ap.add_argument("--lock-timeout", type=int, default=5, help="innodb_lock_wait_timeout in seconds")
    ap.add_argument("--queries", default=str(ROOT / "queries" / "mysql_queries.sql"))
    ap.add_argument("--out", default=str(ROOT / "results" / "performance"))
    ap.add_argument("--seed", type=int, default=42)
    a = ap.parse_args()
    random.seed(a.seed)

    admin = connect(database=DB)
    cur = admin.cursor()
    reader_sql = None
    if "readwrite" in a.scenarios:
        queries = dict(read_queries(a.queries))
        if a.reader_query not in queries:
            raise SystemExit(f"query {a.reader_query} not found in {a.queries}")
        reader_sql = queries[a.reader_query]

    cleanup(cur, admin)                                  
    before = fingerprint(cur)
    cur.execute("SELECT user_id, country_id FROM orders ORDER BY order_id LIMIT 1")
    user, country = cur.fetchone()
    cur.execute("SELECT VERSION(), @@transaction_isolation, @@innodb_lock_wait_timeout, "
                "@@innodb_buffer_pool_size")
    version, iso, lw, pool = cur.fetchone()
    res = {"environment": {"mysql": version, "isolation": iso, "innodb_lock_wait_timeout": lw,
                           "session_lock_timeout_used": a.lock_timeout,
                           "innodb_buffer_pool_mb": round(int(pool) / 1048576),
                           "cpus_visible": os.cpu_count(), "python": platform.python_version(),
                           "os": platform.platform(),
                           "date": datetime.now().isoformat(timespec="seconds"),
                           "clients": a.clients, "repeat": a.repeat, "stock": a.stock,
                           "ops_per_client": a.ops_per_client, "duration_s": a.duration,
                           "readers": a.readers, "reader_query": a.reader_query,
                           "max_retries": a.max_retries},
           "scenarios": {}}
    ctx = {"admin": admin, "cur": cur, "user": user, "country": country}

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
                        elif name == "invoice_numbers":
                            row = scenario_own_products(a, ctx, clients, "max_plus_one")
                        else:
                            row = scenario_readwrite(a, ctx, clients, reader_sql)
                    finally:
                        cleanup(cur, admin)
                    rows.append(row)
                    if name == "readwrite":
                        print(f"  {clients:>3} writers, run {rep + 1}: writers {row['writer_ops_s_alone']}"
                              f" -> {row['writer_ops_s_mixed']} ops/s, reader p50 "
                              f"{row['reader_p50_ms_alone']} -> {row['reader_p50_ms_mixed']} ms, "
                              f"violations {row['probe_violations']}, correct {row['correct']}")
                    else:
                        print(f"  {clients:>3} clients, run {rep + 1}: {row['ok']} ok, "
                              f"{row['rejected']} rejected, {row['throughput_ops_s']} ops/s, "
                              f"p95 {row['p95_ms']} ms, retries {row['retries']} "
                              f"(deadlocks {row['deadlocks']}, timeouts {row['lock_timeouts']}, "
                              f"dup keys {row['duplicate_keys']}), correct {row['correct']}")
                res["scenarios"][name][clients] = rows
    finally:
        cleanup(cur, admin)
        res["data_unchanged"] = fingerprint(cur) == before
        out = Path(a.out)
        out.mkdir(parents=True, exist_ok=True)
        (out / "mysql_concurrency.json").write_text(json.dumps(res, indent=2, default=str))
        write_summary(res, out / "mysql_concurrency_summary.md")
        print(f"\nSaved {out}/mysql_concurrency.json and mysql_concurrency_summary.md")
        if not res["data_unchanged"]:
            print("WARNING: the data is different from before the run. "
                  "Reload it with: python src/mysql/load_mysql.py")
        admin.close()
    bad = [(n, c) for n, d in res["scenarios"].items() for c, rows in d.items()
           if not all(r["correct"] for r in rows)]
    if bad:
        print("WARNING: incorrect results in", bad)
        sys.exit(1)


if __name__ == "__main__":
    main()
