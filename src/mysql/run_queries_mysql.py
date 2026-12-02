import argparse
import csv
import json
import os
import re
import statistics
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
# project root = first parent folder that contains sql/mysql_schema.sql
ROOT = next((p for p in [HERE, *HERE.parents]
             if (p / "sql" / "mysql_schema.sql").exists()), HERE.parent)

# reuse the single load_mysql.py (src/mysql/ or src/) instead of a copy here
for _d in (ROOT / "src" / "mysql", ROOT / "src"):
    if (_d / "load_mysql.py").exists():
        sys.path.insert(0, str(_d))
        break


def locate(name):
    for d in (HERE, ROOT / "queries", ROOT / "sql", ROOT / "src" / "mysql"):
        if (d / name).exists():
            return str(d / name)
    return str(HERE / name)

from load_mysql import connect  


def read_queries(path):
    
    queries = []
    for chunk in Path(path).read_text(encoding="utf-8").split(";"):
        lines = chunk.splitlines()
        sql = "\n".join(l for l in lines if not l.strip().startswith("--")).strip()
        number = None
        for l in lines:
            m = re.match(r"\s*--\s*@query\s+(\d+)", l)
            if m:
                number = int(m.group(1))
        if sql and not sql.upper().startswith("USE "):
            queries.append((number or len(queries) + 1, sql))
    return queries


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--file", default=locate("mysql_queries.sql"))
    ap.add_argument("--repeat", type=int, default=3)
    ap.add_argument("--only", type=int, nargs="*", help="query numbers, e.g. 5 8")
    ap.add_argument("--out", default=str(ROOT / "results" / "queries_mysql"))
    ap.add_argument("--times", default=str(ROOT / "results" / "mysql_query_times.json"))
    a = ap.parse_args()

    queries = read_queries(a.file)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    if not a.only:                      # full run: remove results of an older query set
        for old in out.glob("q*.csv"):
            old.unlink()
    conn = connect(database=os.getenv("MYSQL_DATABASE", "online_retail"))
    cur = conn.cursor()

    summary = {}
    print(f"{'query':<6}{'rows':>7}{'min s':>10}{'avg s':>10}   all runs")
    for n, sql in queries:
        if a.only and n not in a.only:
            continue
        times = []
        for _ in range(a.repeat):
            t = time.perf_counter()
            cur.execute(sql)
            rows = cur.fetchall()
            times.append(round(time.perf_counter() - t, 4))
        with open(out / f"q{n}.csv", "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(cur.column_names)
            w.writerows(rows)
        summary[f"Q{n}"] = {"rows": len(rows), "seconds": times}
        print(f"Q{n:<5}{len(rows):>7}{min(times):>10.4f}"
              f"{statistics.mean(times):>10.4f}   {times}")

    cur.close()
    conn.close()
    Path(a.times).parent.mkdir(parents=True, exist_ok=True)
    Path(a.times).write_text(json.dumps(summary, indent=2))
    print(f"\nSaved {a.times} and {out}/q*.csv")


if __name__ == "__main__":
    main()
