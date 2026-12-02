
import argparse
import json
import os
import sys
import time
from pathlib import Path

import mysql.connector
import pandas as pd

def find_root():
    here = Path(__file__).resolve().parent
    for p in [here, *here.parents]:
        if (p / "sql" / "mysql_schema.sql").exists():
            return p
    return here.parent


ROOT = find_root()


TABLES = [
    ("countries",   ["country_id", "name"]),
    ("locations",   ["location_id", "country_id", "city", "latitude", "longitude"]),
    ("users",       ["user_id", "name", "location_id"]),
    ("products",    ["stock_code", "description", "current_price", "stock"]),
    ("orders",      ["order_id", "user_id", "country_id", "order_date",
                     "canceled", "total_amount", "total_items"]),
    ("invoices",    ["invoice_no", "order_id", "invoice_date", "total_amount"]),
    ("order_lines", ["line_id", "order_id", "stock_code", "quantity", "unit_price"]),
]


NULLABLE = {"locations": ["latitude", "longitude"]}

BATCH = 5000


def connect(database=None, local_infile=False):
    return mysql.connector.connect(
        host=os.getenv("MYSQL_HOST", "localhost"),
        port=int(os.getenv("MYSQL_PORT", "3306")),
        user=os.getenv("MYSQL_USER", "root"),
        password=os.getenv("MYSQL_PASSWORD", ""),
        database=database,
        charset="utf8mb4",
        collation="utf8mb4_unicode_ci", 
        allow_local_infile=local_infile,
        autocommit=False,
    )


def run_schema(path):
 
    text = Path(path).read_text(encoding="utf-8")
    lines = [l for l in text.splitlines() if not l.strip().startswith("--")]
    statements = [s.strip() for s in "\n".join(lines).split(";") if s.strip()]
    conn = connect()
    cur = conn.cursor()
    for s in statements:
        cur.execute(s)
    conn.commit()
    cur.close()
    conn.close()
    return len(statements)


def load_insert(conn, table, cols, csv_path):
    df = pd.read_csv(csv_path, dtype=str, keep_default_na=False)
    for c in NULLABLE.get(table, []):
        df[c] = df[c].where(df[c] != "", None)
    df = df[cols].astype(object).where(df[cols].notna(), None)
    rows = list(df.itertuples(index=False, name=None))
    sql = (f"INSERT INTO {table} ({', '.join(cols)}) "
           f"VALUES ({', '.join(['%s'] * len(cols))})")
    cur = conn.cursor()
    for i in range(0, len(rows), BATCH):
        cur.executemany(sql, rows[i:i + BATCH])
    conn.commit()
    cur.close()
    return len(rows)


def load_infile(conn, table, cols, csv_path):
    path = Path(csv_path).resolve().as_posix()    
    nullable = NULLABLE.get(table, [])
    col_list = ", ".join(f"@{c}" if c in nullable else c for c in cols)
    set_clause = (" SET " + ", ".join(f"{c} = NULLIF(@{c}, '')" for c in nullable)
                  if nullable else "")
    sql = (f"LOAD DATA LOCAL INFILE '{path}' INTO TABLE {table} "
           "CHARACTER SET utf8mb4 "
           "FIELDS TERMINATED BY ',' OPTIONALLY ENCLOSED BY '\"' "
           "LINES TERMINATED BY '\\n' IGNORE 1 LINES "
           f"({col_list}){set_clause}")
    cur = conn.cursor()
    cur.execute(sql)
    conn.commit()
    n = cur.rowcount
    cur.close()
    return n


#  checks
CHECKS = {
    "orders.total_amount != SUM(lines)": """
        SELECT COUNT(*) FROM orders o JOIN (
            SELECT order_id, SUM(quantity * unit_price) AS t FROM order_lines GROUP BY order_id
        ) l USING (order_id) WHERE ABS(o.total_amount - l.t) > 0.005""",
    "orders.total_items != SUM(quantity)": """
        SELECT COUNT(*) FROM orders o JOIN (
            SELECT order_id, SUM(quantity) AS q FROM order_lines GROUP BY order_id
        ) l USING (order_id) WHERE o.total_items <> l.q""",
    "orders without lines": """
        SELECT COUNT(*) FROM orders o
        LEFT JOIN order_lines l USING (order_id) WHERE l.line_id IS NULL""",
    "orders without invoice (1-to-1)": """
        SELECT COUNT(*) FROM orders o
        LEFT JOIN invoices i USING (order_id) WHERE i.invoice_no IS NULL""",
    "invoice total/date != order": """
        SELECT COUNT(*) FROM invoices i JOIN orders o USING (order_id)
        WHERE i.total_amount <> o.total_amount OR i.invoice_date <> o.order_date""",
    "canceled order with positive quantity": """
        SELECT COUNT(*) FROM orders o JOIN order_lines l USING (order_id)
        WHERE o.canceled = 1 AND l.quantity > 0""",
    "non-canceled order with negative quantity": """
        SELECT COUNT(*) FROM orders o JOIN order_lines l USING (order_id)
        WHERE o.canceled = 0 AND l.quantity < 0""",
    "canceled flag != invoice_no starts with 'C'": """
        SELECT COUNT(*) FROM orders o JOIN invoices i USING (order_id)
        WHERE o.canceled <> (i.invoice_no LIKE 'C%')""",
    "users without location": """
        SELECT COUNT(*) FROM users u
        LEFT JOIN locations l USING (location_id) WHERE l.location_id IS NULL""",
    "locations with coordinates out of range": """
        SELECT COUNT(*) FROM locations
        WHERE ABS(latitude) > 90 OR ABS(longitude) > 180""",
    "locations.coordinates != latitude/longitude": """
        SELECT COUNT(*) FROM locations
        WHERE ROUND(ST_X(coordinates), 6) <> COALESCE(longitude, 0)
           OR ROUND(ST_Y(coordinates), 6) <> COALESCE(latitude, 0)""",
    "products.current_price != price of latest order line": """
        SELECT COUNT(*) FROM products p
        JOIN order_lines l ON l.stock_code = p.stock_code
        WHERE l.line_id = (SELECT MAX(line_id) FROM order_lines
                           WHERE stock_code = p.stock_code)
          AND l.unit_price <> p.current_price""",
    "orphan order_lines (FK sanity)": """
        SELECT COUNT(*) FROM order_lines l
        LEFT JOIN orders o USING (order_id) WHERE o.order_id IS NULL""",
}


INFO = {
    "orders whose country differs from the user's location country": """
        SELECT COUNT(*) FROM orders o
        JOIN users u USING (user_id)
        JOIN locations l ON l.location_id = u.location_id
        WHERE o.country_id <> l.country_id""",
}

FINGERPRINT = {
    "sum_line_amount": "SELECT ROUND(SUM(quantity * unit_price), 2) FROM order_lines",
    "sum_current_price": "SELECT ROUND(SUM(current_price), 2) FROM products",
    "sum_quantity": "SELECT SUM(quantity) FROM order_lines",
    "sum_order_total_amount": "SELECT SUM(total_amount) FROM orders",
    "canceled_orders": "SELECT SUM(canceled) FROM orders",
    "distinct_products_sold": "SELECT COUNT(DISTINCT stock_code) FROM order_lines",
    "locations_with_users": "SELECT COUNT(DISTINCT location_id) FROM users",
    "distinct_active_users": "SELECT COUNT(DISTINCT user_id) FROM orders",
    "min_order_date": "SELECT MIN(order_date) FROM orders",
    "max_order_date": "SELECT MAX(order_date) FROM orders",
}


def scalar(cur, sql):
    cur.execute(sql)
    v = cur.fetchone()[0]
    return float(v) if hasattr(v, "as_tuple") else (str(v) if hasattr(v, "isoformat") else v)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--method", choices=["insert", "load_data"], default="insert")
    ap.add_argument("--data-dir", default=str(ROOT / "data" / "processed"))
    ap.add_argument("--schema", default=str(ROOT / "sql" / "mysql_schema.sql"))
    ap.add_argument("--results-dir", default=str(ROOT / "results"))
    a = ap.parse_args()

    # 1) schema 
    t0 = time.perf_counter()
    n = run_schema(a.schema)
    t_schema = time.perf_counter() - t0
    print(f"Schema created ({n} statements) in {t_schema:.2f}s")

    # 2) load 
    db = os.getenv("MYSQL_DATABASE", "online_retail")
    conn = connect(database=db, local_infile=(a.method == "load_data"))
    loader = load_insert if a.method == "insert" else load_infile
    timings, loaded = {}, {}
    total0 = time.perf_counter()
    for table, cols in TABLES:
        csv_path = Path(a.data_dir) / f"{table}.csv"
        t = time.perf_counter()
        loaded[table] = loader(conn, table, cols, csv_path)
        timings[table] = round(time.perf_counter() - t, 3)
        print(f"  {table:<12} {loaded[table]:>7} rows  {timings[table]:>8.3f}s")
    total = round(time.perf_counter() - total0, 3)
    print(f"Total load time ({a.method}): {total}s")

    # 3) verify 
    cur = conn.cursor()
    ok = True
    counts = {}
    print("\nRow counts (CSV vs MySQL)")
    for table, _ in TABLES:
        csv_rows = sum(1 for _ in open(Path(a.data_dir) / f"{table}.csv",
                                       encoding="utf-8")) - 1
        db_rows = scalar(cur, f"SELECT COUNT(*) FROM {table}")
        counts[table] = db_rows
        flag = "OK" if csv_rows == db_rows else "MISMATCH"
        ok &= csv_rows == db_rows
        print(f"  {table:<12} csv={csv_rows:<7} mysql={db_rows:<7} {flag}")

    print("\nConsistency checks (0 violations expected)")
    for name, sql in CHECKS.items():
        v = scalar(cur, sql)
        ok &= v == 0
        print(f"  {'OK ' if v == 0 else 'FAIL'} {name}: {v}")

    for name, sql in INFO.items():
        print(f"  INFO {name}: {scalar(cur, sql)}")

    fingerprint = {k: scalar(cur, q) for k, q in FINGERPRINT.items()}
    print("\nFingerprint (compare with MongoDB):")
    for k, v in fingerprint.items():
        print(f"  {k}: {v}")
    cur.close()
    conn.close()

    # 4) save 
    Path(a.results_dir).mkdir(parents=True, exist_ok=True)
    out = Path(a.results_dir) / f"mysql_load_{a.method}.json"
    out.write_text(json.dumps({
        "method": a.method, "schema_seconds": round(t_schema, 3),
        "load_seconds_per_table": timings, "load_seconds_total": total,
        "row_counts": counts, "fingerprint": fingerprint, "all_checks_passed": bool(ok),
    }, indent=2))
    print(f"\nSaved {out}")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
