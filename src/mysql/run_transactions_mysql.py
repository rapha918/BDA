"""

For every scenario:
  1. counts rows (orders, order_lines, invoices) and the total stock BEFORE,
  2. runs the statements inside one transaction,
  3. on an error it shows what the transaction had already changed, then
     issues ROLLBACK,
  4. counts again AFTER and checks that the numbers are identical to BEFORE
     (failing scenarios) or changed as expected (successful scenario).

Scenario 1 (expected to succeed) is rolled back by default so the data stays
untouched. Use --commit to keep it. Scenarios that are expected to fail are
always rolled back, even if they unexpectedly succeed.

"""
import argparse
import json
import os
import re
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = next((p for p in [HERE, *HERE.parents]
             if (p / "sql" / "mysql_schema.sql").exists()), HERE.parent)

for _d in (ROOT / "src" / "mysql", ROOT / "src"):
    if (_d / "load_mysql.py").exists():
        sys.path.insert(0, str(_d))
        break


def locate(name):
    for d in (HERE, ROOT / "queries", ROOT / "sql", ROOT / "src" / "mysql"):
        if (d / name).exists():
            return str(d / name)
    return str(HERE / name)


from load_mysql import CHECKS, connect, scalar  

SKIP_CHECKS = {
    "canceled flag != invoice_no starts with 'C'",
    "products.current_price != price of latest order line",
}

SNAPSHOT_SQL = """
    SELECT (SELECT COUNT(*) FROM orders),
           (SELECT COUNT(*) FROM order_lines),
           (SELECT COUNT(*) FROM invoices),
           (SELECT COALESCE(SUM(stock), 0) FROM products)"""


#  parsing
def parse(path):
    
    scenarios = []
    for chunk in Path(path).read_text(encoding="utf-8").split(";"):
        lines = chunk.splitlines()
        comments = [l.strip() for l in lines if l.strip().startswith("--")]
        sql = "\n".join(l for l in lines if not l.strip().startswith("--")).strip()
        name = expect = label = errno = None
        for c in comments:
            m = re.match(r"--\s*@scenario\s+(.*)", c)
            if m:
                name = m.group(1)
            m = re.match(r"--\s*@expect\s+(\w+)(?:\s+(\d+))?", c)
            if m:
                expect = m.group(1).lower()
                errno = int(m.group(2)) if m.group(2) else None
            m = re.match(r"--\s*@show\s+(.*)", c)
            if m:
                label = m.group(1)
        if name:
            scenarios.append({"name": name, "expect": "success",
                              "errno": None, "statements": []})
        if expect:
            scenarios[-1]["expect"] = expect
            scenarios[-1]["errno"] = errno
        if sql and not sql.upper().startswith("USE "):
            scenarios[-1]["statements"].append((label, sql))
    return scenarios


#  helpers
def snapshot(cur):
    cur.execute(SNAPSHOT_SQL)
    r = cur.fetchone()
    return {"orders": int(r[0]), "order_lines": int(r[1]),
            "invoices": int(r[2]), "total_stock": int(r[3])}


def fmt(s):
    return "  ".join(f"{k}={v}" for k, v in s.items())


def changes(before, after):
    d = {k: after[k] - before[k] for k in before if after[k] != before[k]}
    return ", ".join(f"{k} {v:+d}" for k, v in d.items()) or "none"


def show(label, columns, rows):
    print(f"  {label}")
    table = [list(columns)] + [["NULL" if v is None else str(v) for v in r] for r in rows]
    widths = [max(len(r[i]) for r in table) for i in range(len(columns))]
    for n, r in enumerate(table):
        print("    " + "  ".join(v.ljust(w) for v, w in zip(r, widths)))
        if n == 0:
            print("    " + "  ".join("-" * w for w in widths))


def integrity(cur):
    bad = []
    for name, sql in CHECKS.items():
        if name not in SKIP_CHECKS:
            v = scalar(cur, sql)
            if v != 0:
                bad.append((name, v))
    return bad


def visible_elsewhere(order_id):
    other = connect(database=os.getenv("MYSQL_DATABASE", "online_retail"))
    other.autocommit = True
    c = other.cursor()
    c.execute("SELECT COUNT(*) FROM orders WHERE order_id = %s", (order_id,))
    n = c.fetchone()[0]
    c.close()
    other.close()
    return n


#  scenario
def run_scenario(conn, sc, commit):
    cur = conn.cursor()
    expect = sc["expect"]
    want = f", error {sc['errno']}" if sc["errno"] else ""
    print(f"\n=== {sc['name']}   [expected: {expect}{want}]")
    before = snapshot(cur)
    print(f"  before : {fmt(before)}")

    t0 = time.perf_counter()
    error = None
    committed = False
    current = ""
    try:
        for label, sql in sc["statements"]:
            current = " ".join(sql.split())[:70]
            kind = sql.split(None, 1)[0].upper()
            if sql.upper() == "COMMIT":
                inside = snapshot(cur)
                print(f"  inside the transaction, before COMMIT: {fmt(inside)}")
                print(f"  changes so far: {changes(before, inside)}")
                if expect == "failure":
                    raise AssertionError("an error was expected, but every statement succeeded")
                bad = integrity(cur)
                if bad:
                    raise AssertionError("integrity check failed: " + ", ".join(n for n, _ in bad))
                print(f"  integrity checks passed ({len(CHECKS) - len(SKIP_CHECKS)})")
                cur.execute("SELECT @t_order_id")
                order_id = cur.fetchone()[0]
                print(f"  seen from another connection before COMMIT: "
                      f"{visible_elsewhere(order_id)} row(s) of order {order_id}")
                if commit:
                    conn.commit()
                    committed = True
                    print(f"  seen from another connection after COMMIT : "
                          f"{visible_elsewhere(order_id)} row(s) of order {order_id}")
                else:
                    conn.rollback()
                continue
            cur.execute(sql)
            if cur.with_rows:
                show(label or "result", cur.column_names, cur.fetchall())
            elif kind in ("INSERT", "UPDATE", "DELETE"):
                print(f"  {current} ... {cur.rowcount} row(s)")
    except Exception as e:
        error = e
        errno = getattr(e, "errno", None)
        msg = getattr(e, "msg", str(e))
        print(f"  ERROR{f' {errno}' if errno else ''} at: {current}")
        print(f"        {msg}")
        try:
            inside = snapshot(cur)
            print(f"  inside the transaction at the moment of the error: {fmt(inside)}")
            print(f"  changes already made: {changes(before, inside)}")
        except Exception:
            pass
        conn.rollback()
        print("  ROLLBACK issued")

    after = snapshot(cur)
    identical = after == before
    print(f"  after  : {fmt(after)}")

    unexpected = isinstance(error, AssertionError)
    if expect == "failure":
        got = getattr(error, "errno", None)
        wrong_code = sc["errno"] is not None and got != sc["errno"]
        ok = error is not None and not unexpected and not wrong_code and identical
        if ok:
            code = f" (error {got})" if got else ""
            verdict = ("PASSED - the error" + code +
                       " rolled everything back, the database is identical to before")
        elif error is None:
            verdict = "FAILED - no error occurred"
        elif unexpected:
            verdict = "FAILED - " + str(error)
        elif wrong_code:
            verdict = f"FAILED - it failed with error {got}, but error {sc['errno']} was expected"
        else:
            verdict = "FAILED - the database changed after the rollback"
    else:
        if error is not None:
            ok, verdict = False, f"FAILED - unexpected error: {error}"
        elif committed:
            ok = not identical
            verdict = f"PASSED - COMMITTED, changes: {changes(before, after)}"
        else:
            ok = identical
            verdict = "PASSED - worked, then rolled back (dry run), database identical to before"
    print(f"  -> {verdict}")
    cur.close()
    return {"expected": expect, "ok": ok, "verdict": verdict,
            "error": None if error is None else str(error),
            "before": before, "after": after,
            "seconds": round(time.perf_counter() - t0, 4)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--file", default=locate("mysql_transactions.sql"))
    ap.add_argument("--commit", action="store_true",
                    help="keep scenario 1 (default rolls it back)")
    ap.add_argument("--only", type=int, nargs="*", help="scenario numbers")
    ap.add_argument("--out", default=str(ROOT / "results" / "mysql_transaction_results.json"))
    a = ap.parse_args()

    scenarios = parse(a.file)
    conn = connect(database=os.getenv("MYSQL_DATABASE", "online_retail"))
    print("Scenario 1 will be", "COMMITTED" if a.commit else "rolled back (dry run)")
    results = {}
    for n, sc in enumerate(scenarios, start=1):
        if a.only and n not in a.only:
            continue
        results[sc["name"]] = run_scenario(conn, sc, a.commit)
    conn.close()

    print("\nSummary")
    for name, r in results.items():
        print(f"  {'OK  ' if r['ok'] else 'FAIL'} {name}")
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text(json.dumps(results, indent=2))
    print(f"\nSaved {a.out}")
    sys.exit(0 if all(r["ok"] for r in results.values()) else 1)


if __name__ == "__main__":
    main()
