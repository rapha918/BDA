"""
Goal 4 (MySQL part) - baseline, indexes, query plans, DML cost and storage.

One run does, in this order:
  1. lists the indexes that exist and the size of every table (BASELINE)
  2. times the Goal 3 queries (queries/mysql_queries.sql) and saves their
     EXPLAIN ANALYZE plans
  3. times insert / update / delete workloads (all rolled back)
  4. creates the indexes in performance/mysql_indexes.sql and runs ANALYZE TABLE
  5. repeats 1-3 (INDEXED) and checks every query returns the same rows
  6. drops the added indexes again (use --keep-indexes to keep them)
and writes everything to results/performance/.

Data is never changed: the DML workloads run inside transactions that are
rolled back (AUTO_INCREMENT counters still advance, reload to reset them).

Connection settings: same environment variables as load_mysql.py.

Usage:
  python performance/mysql_benchmark.py
  python performance/mysql_benchmark.py --repeat 9 --dml-ops 3000
  python performance/mysql_benchmark.py --indexes apply     # only create the indexes
  python performance/mysql_benchmark.py --indexes drop      # only drop them
"""
import argparse
import csv
import hashlib
import json
import os
import platform
import random
import re
import statistics
import sys
import time
from datetime import datetime, timedelta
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
TABLES = ["countries", "locations", "users", "products", "orders",
          "invoices", "order_lines"]


#  helpers
def text(v):
    return v.decode() if isinstance(v, (bytes, bytearray)) else v


def find(name):
    """Find a helper file next to this script, in the usual folders, or anywhere in the project."""
    for d in (HERE, ROOT / "performance", ROOT / "benchmarks", ROOT / "queries", ROOT / "sql"):
        if (d / name).exists():
            return str(d / name)
    for p in ROOT.rglob(name):
        if ".venv" not in p.parts:
            return str(p)
    return str(HERE / name)


def read_indexes(path):
    """[{table, name, why, sql}] from the '-- @index table.name' markers."""
    out = []
    for chunk in Path(path).read_text(encoding="utf-8").split(";"):
        lines = chunk.splitlines()
        meta = None
        why = []
        for l in lines:
            m = re.match(r"\s*--\s*@index\s+(\w+)\.(\w+)", l)
            if m:
                meta = m.groups()
            elif meta and l.strip().startswith("--"):     
                why.append(l.strip().lstrip("-").strip())
        sql = "\n".join(l for l in lines if not l.strip().startswith("--")).strip()
        if sql and meta:
            out.append({"table": meta[0], "name": meta[1], "sql": sql,
                        "why": " ".join(w for w in why if w and not w.startswith("="))})
    return out


def list_indexes(cur):
    cur.execute(
        "SELECT table_name, index_name, non_unique, seq_in_index, column_name "
        "FROM information_schema.statistics WHERE table_schema = %s "
        "ORDER BY table_name, index_name, seq_in_index", (DB,))
    idx = {}
    for t, n, nu, _, c in cur.fetchall():
        d = idx.setdefault((text(t), text(n)), {"unique": not int(nu), "columns": []})
        d["columns"].append(text(c))
    return [{"table": t, "index": n, "unique": d["unique"],
             "columns": ", ".join(d["columns"])} for (t, n), d in sorted(idx.items())]


def analyze(cur, tables):
    for t in tables:
        cur.execute(f"ANALYZE TABLE {t}")
        cur.fetchall()


def table_sizes(cur):
    cur.execute("SET SESSION information_schema_stats_expiry = 0")
    analyze(cur, TABLES)
    cur.execute(
        "SELECT table_name, table_rows, data_length, index_length "
        "FROM information_schema.tables WHERE table_schema = %s", (DB,))
    return {text(t): {"rows": int(r or 0), "data_bytes": int(d), "index_bytes": int(i)}
            for t, r, d, i in cur.fetchall()}


def explain_analyze(cur, sql):
    cur.execute("EXPLAIN ANALYZE " + sql)
    return "\n".join(str(text(r[0])) for r in cur.fetchall())


def stats(times):
    ms = [t * 1000 for t in times]
    return {"median_ms": round(statistics.median(ms), 3),
            "mean_ms": round(statistics.mean(ms), 3),
            "min_ms": round(min(ms), 3),
            "stdev_ms": round(statistics.pstdev(ms), 3),
            "runs_ms": [round(x, 3) for x in ms]}


#  comparing results
def is_num(v):
    return isinstance(v, (int, float, Decimal)) and not isinstance(v, bool)


def compare_rows(cols, a, b, tol=1e-6):
    """
    Compare two result sets by VALUE (1.50 equals 1.5, so a different decimal
    scale is not a difference). Numbers may differ by tol (relative to
    max(1, |value|)), which covers floating-point noise from a different
    summation order. Rows must be in the same order.
    """
    info = {"rows_a": len(a), "rows_b": len(b)}
    if len(a) != len(b):
        info["verdict"] = "different number of rows"
        return info
    diffs, maxdiff = [], {}
    for i, (ra, rb) in enumerate(zip(a, b)):
        for c, va, vb in zip(cols, ra, rb):
            if va == vb:
                continue
            if is_num(va) and is_num(vb):
                d = abs(float(va) - float(vb))
                maxdiff[c] = max(maxdiff.get(c, 0.0), d)
                if d <= tol * max(1.0, abs(float(va))):
                    continue
            diffs.append((i, c, va, vb))
    info["different_values"] = len(diffs)
    info["max_numeric_diff"] = {k: float(v) for k, v in maxdiff.items()}
    info["examples"] = [(i, c, str(x), str(y)) for i, c, x, y in diffs[:5]]
    if diffs:
        info["verdict"] = "DIFFERENT"
    elif maxdiff:
        info["verdict"] = "equal within numeric tolerance"
    else:
        info["verdict"] = "identical"
    return info


def describe(info):
    if info["verdict"] in ("identical",):
        return "yes"
    if info["verdict"] == "equal within numeric tolerance":
        worst = max(info["max_numeric_diff"].values())
        return f"yes (numeric noise up to {worst:.1e})"
    return "**NO**"


#  queries
def bench_queries(cur, queries, repeat, tag, plans_dir, store):
    result = {}
    for n, sql in queries:
        cur.execute(sql)                       # warm-up, also gives the rows to compare
        rows = cur.fetchall()
        store[(tag, n)] = (list(cur.column_names), rows)
        digest = hashlib.md5(repr(rows).encode()).hexdigest()
        times = []
        for _ in range(repeat):
            t = time.perf_counter()
            cur.execute(sql)
            cur.fetchall()
            times.append(time.perf_counter() - t)
        (plans_dir / f"{tag}_q{n}.txt").write_text(explain_analyze(cur, sql), encoding="utf-8")
        result[f"Q{n}"] = {"rows": len(rows), "digest": digest, **stats(times)}
        print(f"  Q{n:<2} {len(rows):>4} rows   median {result[f'Q{n}']['median_ms']:>9.3f} ms")
    return result


#  DML
def bench_dml(conn, cur, repeat, n_ops, n_orders, seed):
    """Insert / update / delete workloads. Every repeat is rolled back."""
    rng = random.Random(seed)
    cur.execute("SELECT order_id FROM orders")
    order_ids = [r[0] for r in cur.fetchall()]
    cur.execute("SELECT line_id FROM order_lines")
    line_ids = [r[0] for r in cur.fetchall()]
    cur.execute("SELECT stock_code, current_price FROM products")
    products = cur.fetchall()
    cur.execute("SELECT user_id FROM users")
    user_ids = [r[0] for r in cur.fetchall()]
    cur.execute("SELECT country_id FROM countries")
    country_ids = [r[0] for r in cur.fetchall()]
    conn.rollback()

    runs = {"insert_order_with_5_lines_and_invoice": [], "update_order_total": [],
            "update_line_quantity": [], "delete_line": []}
    base_date = datetime(2026, 12, 1)
    try:
        _dml_runs(conn, cur, runs, repeat, n_ops, n_orders, rng, base_date,
                  order_ids, line_ids, products, user_ids, country_ids)
    finally:
        conn.rollback()                

    out = {}
    for name, items in runs.items():
        per_op = [secs / n for secs, n in items]
        out[name] = {"operations_per_run": items[0][1], **stats(per_op)}
        print(f"  {name:<40} median {out[name]['median_ms']:>8.4f} ms per operation")
    return out


def _dml_runs(conn, cur, runs, repeat, n_ops, n_orders, rng, base_date,
              order_ids, line_ids, products, user_ids, country_ids):
    for rep in range(repeat):
        # --- insert: order + 5 lines + invoice per operation
        t = time.perf_counter()
        for i in range(n_orders):
            picked = rng.sample(products, 5)
            total = sum(p[1] * 2 for p in picked)
            cur.execute(
                "INSERT INTO orders (user_id, country_id, order_date, canceled, "
                "total_amount, total_items) VALUES (%s, %s, %s, 0, %s, 10)",
                (rng.choice(user_ids), rng.choice(country_ids),
                 base_date + timedelta(minutes=i), total))
            oid = cur.lastrowid
            cur.executemany(
                "INSERT INTO order_lines (order_id, stock_code, quantity, unit_price) "
                "VALUES (%s, %s, 2, %s)", [(oid, p[0], p[1]) for p in picked])
            cur.execute(
                "INSERT INTO invoices (invoice_no, order_id, invoice_date, total_amount) "
                "VALUES (%s, %s, %s, %s)",
                (f"BENCH{rep}-{i}", oid, base_date + timedelta(minutes=i), total))
        runs["insert_order_with_5_lines_and_invoice"].append((time.perf_counter() - t, n_orders))
        conn.rollback()

        # --- update an order total (this column is inside the covering index)
        ids = rng.sample(order_ids, min(n_ops, len(order_ids)))
        t = time.perf_counter()
        for oid in ids:
            cur.execute("UPDATE orders SET total_amount = total_amount + 1 "
                        "WHERE order_id = %s", (oid,))
        runs["update_order_total"].append((time.perf_counter() - t, len(ids)))
        conn.rollback()

        # --- update a line quantity (also inside a covering index)
        ids = rng.sample(line_ids, min(n_ops, len(line_ids)))
        t = time.perf_counter()
        for lid in ids:
            # + SIGN(quantity) moves away from zero, so a canceled line (-1)
            # never becomes 0, which CHECK (quantity <> 0) would reject
            cur.execute("UPDATE order_lines SET quantity = quantity + SIGN(quantity) "
                        "WHERE line_id = %s", (lid,))
        runs["update_line_quantity"].append((time.perf_counter() - t, len(ids)))
        conn.rollback()

        #  delete order lines
        ids = rng.sample(line_ids, min(n_ops, len(line_ids)))
        t = time.perf_counter()
        for lid in ids:
            cur.execute("DELETE FROM order_lines WHERE line_id = %s", (lid,))
        runs["delete_line"].append((time.perf_counter() - t, len(ids)))
        conn.rollback()


#  phases
def run_rows(cur, sql):
    cur.execute(sql)
    rows = cur.fetchall()
    return list(cur.column_names), rows


def snapshot(conn, cur, queries, a, tag, plans_dir, store, dml=True):
    sizes = table_sizes(cur)        # before any DML: rolled back inserts would inflate the sizes
    print(f"\n[{tag.upper()}] queries")
    q = bench_queries(cur, queries, a.repeat, tag, plans_dir, store)
    d = None
    if dml:
        print(f"[{tag.upper()}] insert / update / delete")
        d = bench_dml(conn, cur, a.dml_repeat, a.dml_ops, a.dml_orders, a.seed)
    return {"indexes": list_indexes(cur), "sizes": sizes,
            "queries": q, "dml": d}


def data_fingerprint(cur):
    cur.execute("SELECT (SELECT COUNT(*) FROM orders), (SELECT COUNT(*) FROM order_lines), "
                "(SELECT COUNT(*) FROM invoices), (SELECT SUM(quantity) FROM order_lines), "
                "(SELECT SUM(total_amount) FROM orders), (SELECT SUM(stock) FROM products)")
    return [str(x) for x in cur.fetchone()]


def apply_indexes(cur, indexes):
    existing = {(i["table"], i["index"]) for i in list_indexes(cur)}
    for ix in indexes:
        if (ix["table"], ix["name"]) not in existing:
            cur.execute(ix["sql"])
            print(f"  created {ix['table']}.{ix['name']}")
    analyze(cur, sorted({ix["table"] for ix in indexes}))


def drop_index(cur, table, name):
    """
    DROP INDEX, also when MySQL refuses with error 1553 (index needed by a
    foreign key). InnoDB silently replaces the automatic foreign key index by a
    new index that starts with the same columns. Before that new index can be
    dropped, the foreign key needs its own index again (named like the constraint).
    """
    try:
        cur.execute(f"DROP INDEX {name} ON {table}")
        return
    except Exception as e:
        if getattr(e, "errno", None) != 1553:
            raise
    cols = next(i["columns"].split(", ") for i in list_indexes(cur)
                if i["table"] == table and i["index"] == name)
    cur.execute(
        "SELECT constraint_name, GROUP_CONCAT(column_name ORDER BY ordinal_position) "
        "FROM information_schema.key_column_usage "
        "WHERE table_schema = %s AND table_name = %s AND referenced_table_name IS NOT NULL "
        "GROUP BY constraint_name", (DB, table))
    for cname, fk_cols in cur.fetchall():
        fk_cols = text(fk_cols).split(",")
        if cols[:len(fk_cols)] == fk_cols:
            cur.execute(f"CREATE INDEX {text(cname)} ON {table} ({', '.join(fk_cols)})")
            print(f"  recreated the foreign key index {text(cname)} on {table}({', '.join(fk_cols)})")
    cur.execute(f"DROP INDEX {name} ON {table}")


def drop_indexes(cur, indexes):
    existing = {(i["table"], i["index"]) for i in list_indexes(cur)}
    for ix in indexes:
        if (ix["table"], ix["name"]) in existing:
            drop_index(cur, ix["table"], ix["name"])
            print(f"  dropped {ix['table']}.{ix['name']}")
    analyze(cur, sorted({ix["table"] for ix in indexes}))


def restore_baseline(conn, cur, indexes):
    """Drop the added indexes. Never raises: the results are already saved."""
    print("\nRestoring the baseline schema ...")
    try:
        drop_indexes(cur, indexes)
        conn.commit()
    except Exception as e:
        print(f"WARNING: could not drop all added indexes: {e}\n"
              "  Run 'python performance/mysql_benchmark.py --indexes drop' "
              "or reload the database with load_mysql.py")


def mb(b):
    return b / 1024 / 1024


def write_summary(res, indexes, path):
    b, i, o = res["baseline"], res["indexed"], res.get("optimized")
    L = ["# MySQL performance summary", "",
         f"Environment: {json.dumps(res['environment'])}", "",
         "Phases: baseline = original queries and only the automatic indexes, "
         "indexed = original queries with the added indexes, "
         "optimized = rewritten queries (performance/mysql_query_optimizations.sql) with the added indexes.", "",
         ("**The optimized phase did not run** (" + res["optimized_skipped"] + ")." if res.get("optimized_skipped") else ""), "",
         "## Query times (median of warm runs)", "",
         "| Query | rows | baseline ms | indexed ms | optimized ms | speed-up indexed | "
         "speed-up optimized | same result |",
         "|---|---|---|---|---|---|---|---|"]
    for q, v in b["queries"].items():
        w = i["queries"][q]
        x = o["queries"][q] if o else None
        sp = v["median_ms"] / w["median_ms"] if w["median_ms"] else float("inf")
        sx = v["median_ms"] / x["median_ms"] if x and x["median_ms"] else None
        cmp_ = res["comparison"]
        parts = [describe(cmp_[ph][q]) for ph in ("indexed", "optimized") if ph in cmp_]
        same = parts[0] if len(set(parts)) == 1 else " / ".join(parts)
        opt_ms = "%.3f" % x["median_ms"] if x else "-"
        opt_sp = "%.2fx" % sx if sx else "-"
        L.append(f"| {q} | {v['rows']} | {v['median_ms']:.3f} | {w['median_ms']:.3f} | "
                 f"{opt_ms} | {sp:.2f}x | {opt_sp} | {same} |")
    bad = [(ph, q, info) for ph, d in res["comparison"].items() for q, info in d.items()
           if info["verdict"] in ("DIFFERENT", "different number of rows")]
    if bad:
        L += ["", "## Results that differ from the baseline", ""]
        for ph, q, info in bad:
            L.append(f"- {q} ({ph}): {info['verdict']}, rows {info['rows_a']} vs {info['rows_b']}, "
                     f"max numeric diff {info.get('max_numeric_diff')}, examples (row, column, baseline, other): "
                     f"{info.get('examples')}")
    L += ["", "## Insert / update / delete (median ms per operation)", "",
          "| Operation | baseline | indexed | change |", "|---|---|---|---|"]
    for k, v in b["dml"].items():
        w = i["dml"][k]
        ch = (w["median_ms"] / v["median_ms"] - 1) * 100 if v["median_ms"] else 0
        L.append(f"| {k} | {v['median_ms']:.4f} | {w['median_ms']:.4f} | {ch:+.1f}% |")
    L += ["", "## Storage (MB)", "",
          "| Table | data | index baseline | index with new indexes | extra |",
          "|---|---|---|---|---|"]
    tb = ti = 0
    for t in TABLES:
        x, y = b["sizes"][t], i["sizes"][t]
        tb += x["index_bytes"]
        ti += y["index_bytes"]
        L.append(f"| {t} | {mb(x['data_bytes']):.2f} | {mb(x['index_bytes']):.2f} | "
                 f"{mb(y['index_bytes']):.2f} | {mb(y['index_bytes'] - x['index_bytes']):+.2f} |")
    L.append(f"| **total index** | | {mb(tb):.2f} | {mb(ti):.2f} | {mb(ti - tb):+.2f} |")
    L += ["", "## Indexes added", ""]
    L += [f"- `{ix['table']}.{ix['name']}`: {ix['why']}" for ix in indexes]
    L += ["", "Query plans: results/performance/mysql_plans/ "
              "(baseline_qN.txt, indexed_qN.txt and optimized_qN.txt)."]
    Path(path).write_text("\n".join(L) + "\n", encoding="utf-8")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--queries", default=str(ROOT / "queries" / "mysql_queries.sql"))
    ap.add_argument("--indexes-file", default=find("mysql_indexes.sql"))
    ap.add_argument("--variants", default=find("mysql_query_optimizations.sql"),
                    help="rewritten queries for the optimized phase (optional)")
    ap.add_argument("--out", default=str(ROOT / "results" / "performance"))
    ap.add_argument("--repeat", type=int, default=7, help="timed runs per query")
    ap.add_argument("--dml-repeat", type=int, default=3, help="repeats of each DML workload")
    ap.add_argument("--dml-ops", type=int, default=2000, help="updates / deletes per repeat")
    ap.add_argument("--dml-orders", type=int, default=300, help="orders inserted per repeat")
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--keep-indexes", action="store_true")
    ap.add_argument("--compare-only", action="store_true",
                    help="only run each rewritten query next to the original and show any difference")
    ap.add_argument("--indexes", choices=["apply", "drop"],
                    help="only create or drop the added indexes, then exit")
    a = ap.parse_args()

    indexes = read_indexes(a.indexes_file)
    conn = connect(database=DB)
    cur = conn.cursor()

    if a.indexes:
        (apply_indexes if a.indexes == "apply" else drop_indexes)(cur, indexes)
        conn.commit()
        return

    if a.compare_only:
        variants = dict(read_queries(a.variants))
        orig = dict(read_queries(a.queries))
        worst = False
        for n, sql in variants.items():
            cols, ra = run_rows(cur, orig[n])
            _, rb = run_rows(cur, sql)
            info = compare_rows(cols, ra, rb)
            print(f"Q{n}: {info['verdict']} (rows {info['rows_a']} vs {info['rows_b']})")
            if info["verdict"] not in ("identical", "equal within numeric tolerance"):
                worst = True
                print("   max numeric differences:", info.get("max_numeric_diff"))
                for ex in info.get("examples", []):
                    print("   row", ex[0], "column", ex[1], "original:", ex[2], "rewritten:", ex[3])
            elif info["verdict"] != "identical":
                print("   max numeric differences:", info["max_numeric_diff"])
        sys.exit(1 if worst else 0)

    out = Path(a.out)
    plans = out / "mysql_plans"
    plans.mkdir(parents=True, exist_ok=True)
    queries = read_queries(a.queries)

    cur.execute("SELECT VERSION()")
    version = text(cur.fetchone()[0])
    cur.execute("SHOW VARIABLES LIKE 'innodb_buffer_pool_size'")
    pool = int(cur.fetchone()[1])
    res = {"environment": {"mysql": version, "innodb_buffer_pool_mb": round(mb(pool)),
                           "cpus_visible": os.cpu_count(), "python": platform.python_version(),
                           "os": platform.platform(), "date": datetime.now().isoformat(timespec="seconds"),
                           "repeat": a.repeat, "dml_repeat": a.dml_repeat,
                           "dml_ops": a.dml_ops, "dml_orders": a.dml_orders}}

    fp_before = data_fingerprint(cur)
    store = {}
    print("Removing any of the proposed indexes so the baseline is clean ...")
    drop_indexes(cur, indexes)
    analyze(cur, TABLES)            # same fresh statistics for the baseline as for the other phases
    finished = False
    try:
        res["baseline"] = snapshot(conn, cur, queries, a, "baseline", plans, store)
        print("\nCreating the proposed indexes ...")
        apply_indexes(cur, indexes)
        res["indexed"] = snapshot(conn, cur, queries, a, "indexed", plans, store)
        if not Path(a.variants).exists():
            res["optimized_skipped"] = f"file not found: {a.variants}"
            print(f"\nWARNING: rewritten queries not found ({a.variants}), so the optimized "
                  "phase is SKIPPED.\n  Put mysql_query_optimizations.sql next to this script "
                  "or pass --variants PATH")
        else:
            variants = dict(read_queries(a.variants))
            optimized = [(n, variants.get(n, sql)) for n, sql in queries]
            print(f"\nRewritten queries: Q{', Q'.join(str(n) for n in variants)}")
            res["optimized"] = snapshot(conn, cur, optimized, a, "optimized", plans, store, dml=False)
        finished = True
    finally:
        conn.rollback()                 # DDL below would otherwise COMMIT open changes
        if not finished and not a.keep_indexes:
            restore_baseline(conn, cur, indexes)      # the run failed half way

    res["indexes_added"] = indexes
    res["comparison"] = {}
    for ph in ("indexed", "optimized"):
        if ph in res:
            res["comparison"][ph] = {
                q: compare_rows(*[store[("baseline", n)][0]],
                                store[("baseline", n)][1], store[(ph, n)][1])
                for n, _ in queries for q in [f"Q{n}"]}
    res["data_unchanged"] = data_fingerprint(cur) == fp_before
    if not res["data_unchanged"]:
        print("\nWARNING: the data is different from before the run. "
              "Reload it with: python src/mysql/load_mysql.py")

    # save everything BEFORE the cleanup, so a cleanup problem cannot lose the results
    (out / "mysql_benchmark.json").write_text(json.dumps(res, indent=2, default=str))
    write_summary(res, indexes, out / "mysql_benchmark_summary.md")
    for tag in ("baseline", "indexed"):
        with open(out / f"mysql_indexes_{tag}.csv", "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=["table", "index", "unique", "columns"])
            w.writeheader()
            w.writerows(res[tag]["indexes"])
    print(f"\nSaved {out}/mysql_benchmark.json, mysql_benchmark_summary.md, "
          f"mysql_indexes_*.csv and mysql_plans/")

    if not a.keep_indexes:
        restore_baseline(conn, cur, indexes)
    mism = [f"{q} ({ph})" for ph, d in res["comparison"].items() for q, i in d.items()
            if i["verdict"] in ("DIFFERENT", "different number of rows")]
    if mism:
        print("WARNING: results changed after indexing for", mism)
        sys.exit(1)


if __name__ == "__main__":
    main()
