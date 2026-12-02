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


def parse(path):
    ops = []
    cur = {"name": None, "first_comment": None, "statements": []}

    def close():
        nonlocal cur
        name = cur["name"] or cur["first_comment"] or f"operation {len(ops) + 1}"
        ops.append({"name": name, "statements": cur["statements"]})
        cur = {"name": None, "first_comment": None, "statements": []}

    for chunk in Path(path).read_text(encoding="utf-8").split(";"):
        lines = chunk.splitlines()
        comments = [l.strip() for l in lines if l.strip().startswith("--")]
        sql = "\n".join(l for l in lines if not l.strip().startswith("--")).strip()
        label = None
        for c in comments:
            m = re.match(r"--\s*@operation\s+(.*)", c)
            if m:
                cur["name"] = m.group(1)
                continue
            m = re.match(r"--\s*@show\s+(.*)", c)
            if m:
                label = m.group(1)
                continue
            text = c.lstrip("-").strip()
            if text and not text.startswith("=") and cur["first_comment"] is None:
                cur["first_comment"] = text[:70]
        if not sql:
            continue
        if sql.upper().startswith("USE "):         
            cur = {"name": None, "first_comment": None, "statements": []}
            continue
        cur["statements"].append((label, sql))
        if sql.upper() == "COMMIT":
            close()
    if cur["statements"]:                       
        close()
    if not ops:
        raise SystemExit(f"{path}\n  contains no operations (no statements found)")
    return ops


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
        if name in SKIP_CHECKS:
            continue
        v = scalar(cur, sql)
        if v != 0:
            bad.append((name, v))
    return bad


def run_operation(conn, op, commit):
    cur = conn.cursor()
    print(f"\n=== {op['name']}")
    t0 = time.perf_counter()
    result = "FAILED"
    try:
        for label, sql in op["statements"]:
            kind = sql.split(None, 1)[0].upper()
            if sql.upper() == "COMMIT":
                bad = integrity(cur)
                if bad:
                    for name, v in bad:
                        print(f"  CHECK FAILED: {name}: {v}")
                    raise RuntimeError("integrity check failed")
                print(f"  integrity checks passed ({len(CHECKS) - len(SKIP_CHECKS)})")
                if commit:
                    conn.commit()
                    result = "COMMITTED"
                else:
                    conn.rollback()
                    result = "ROLLED BACK (dry run)"
                continue
            cur.execute(sql)
            if cur.with_rows:
                show(label or "result", cur.column_names, cur.fetchall())
            elif kind in ("INSERT", "UPDATE", "DELETE"):
                first = " ".join(sql.split())[:60]
                print(f"  {first} ... {cur.rowcount} row(s)")
                if kind in ("UPDATE", "DELETE") and cur.rowcount == 0:
                    raise RuntimeError("statement matched no rows")
    except Exception as e:
        conn.rollback()
        print(f"  ERROR: {e}")
        result = "FAILED, ROLLED BACK"
    if result == "FAILED":                    
        conn.rollback()
        result = "NO COMMIT IN THIS OPERATION, ROLLED BACK"
    elapsed = round(time.perf_counter() - t0, 4)
    print(f"  -> {result} in {elapsed}s")
    cur.close()
    return {"result": result, "seconds": elapsed}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--file", default=locate("mysql_operations.sql"))
    ap.add_argument("--commit", action="store_true",
                    help="keep the changes (default is a dry run that rolls back)")
    ap.add_argument("--only", type=int, nargs="*", help="operation numbers")
    ap.add_argument("--times", default=str(ROOT / "results" / "mysql_modification_times.json"))
    a = ap.parse_args()

    ops = parse(a.file)
    conn = connect(database=os.getenv("MYSQL_DATABASE", "online_retail"))
    print("Mode:", "COMMIT" if a.commit else "DRY RUN (everything is rolled back)")
    summary = {}
    for n, op in enumerate(ops, start=1):
        if a.only and n not in a.only:
            continue
        summary[op["name"]] = run_operation(conn, op, a.commit)
    conn.close()

    Path(a.times).parent.mkdir(parents=True, exist_ok=True)
    Path(a.times).write_text(json.dumps(summary, indent=2))
    print(f"\nSaved {a.times}")


if __name__ == "__main__":
    main()
