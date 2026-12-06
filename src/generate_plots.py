"""
Generates the plots of the project from the result files (no numbers written by hand).

  python src/generate_plots.py        (from any folder: it finds the project folder)

Reads (each plot is skipped if its file does not exist yet):
  results/mysql_load_insert.json                      load times MySQL
  results/mongodb_load_insert_many.json               load times MongoDB (initial model)
  results/mongodb_optimized_load_insert_many.json     load times MongoDB (optimized model)
  results/performance/mysql_benchmark.json            MySQL queries (median of 7 runs), indexes, DML
  results/performance/mongodb_benchmark.json          MongoDB initial queries (1 run), indexes, plans
  results/performance/mongodb_optimized_benchmark.json  MongoDB optimized queries (1 run), indexes, plans
  results/performance/mysql_concurrency.json          MySQL concurrency tests
  results/performance/mongodb_optimized_concurrency.json  MongoDB optimized concurrency tests

Writes:
  results/plots/*.png
  results/performance/queries_comparison.csv          all query times + rows (table for the report)
"""
import csv
import json
import statistics
from pathlib import Path

import matplotlib
matplotlib.use("Agg")                     # no window, only files
import matplotlib.pyplot as plt


def find_project_root():
    for folder in Path(__file__).resolve().parents:
        if (folder / "data" / "processed").is_dir():
            return folder
    return Path.cwd()


ROOT = find_project_root()
RES = ROOT / "results"
PERF = RES / "performance"
OUT = RES / "plots"
OUT.mkdir(parents=True, exist_ok=True)

QUERIES = ["Q1", "Q2", "Q3", "Q4", "Q5", "Q6", "Q7"]

# one color per system, the same in every plot; gray = "before" (no extra indexes)
C_MYSQL = "#257de0"        # blue
C_MONGO = "#f47230"        # orange
C_MONGO_OPT = "#00b894"    # aqua
C_EXTRA = "#f2a600"        # yellow (4th series)
# concurrency scenarios: own colors + own marker, the same in plots 7 to 10
SCENARIOS = {
    "uncontended":           ("No contention (own products)",       "#257de0", "o"),
    "contended_stock_first": ("Same product, stock updated first",  "#008a17", "D"),
    "contended_lines_first": ("Same product, lines inserted first", "#ec4647", "s"),
    "invoice_numbers":       ("Invoice number = MAX + 1",           "#f2a600", "^"),
}
C_BEFORE = "#a8a8a8"       # neutral gray
C_MYSQL_DARK = "#0e3d7e"   # dark blue (MySQL rewritten queries)
TEXT = "#333333"
GRID = "#e6e6e6"

plt.rcParams.update({
    "font.size": 10, "axes.edgecolor": "#bbbbbb", "axes.labelcolor": TEXT,
    "xtick.color": TEXT, "ytick.color": TEXT, "axes.titleweight": "bold",
    "axes.spines.top": False, "axes.spines.right": False,
})


def load(path):
    """Reads a JSON result file, or returns None (and says so) if it does not exist."""
    if not path.exists():
        print(f"  (skipped: {path.relative_to(ROOT)} not found)")
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def style(ax, ylabel, title):
    ax.set_ylabel(ylabel)
    ax.set_title(title, loc="left")
    ax.grid(axis="y", color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)


def label_bars(ax, bars, fmt="{:.2f}", log=False):
    """Writes the value on top of each bar (the colors alone are not enough)."""
    for b in bars:
        h = b.get_height()
        if h is None or h <= 0:
            continue
        text = f"{h:.3f}" if h < 1 and fmt == "{:.1f}" else fmt.format(h)   # keep small values readable
        ax.annotate(text, (b.get_x() + b.get_width() / 2, h),
                    xytext=(0, 2), textcoords="offset points",
                    ha="center", va="bottom", fontsize=7, color=TEXT)


def grouped_bars(ax, groups, series, log=False, fmt="{:.2f}"):
    """series = list of (label, values, color). Bars with a 2 px gap between them."""
    n = len(series)
    width = 0.8 / n
    x = range(len(groups))
    for i, (lab, values, color) in enumerate(series):
        offs = [j - 0.4 + width * (i + 0.5) for j in x]
        bars = ax.bar(offs, values, width=width * 0.92, label=lab, color=color)
        label_bars(ax, bars, fmt)
    ax.set_xticks(list(x))
    ax.set_xticklabels(groups)
    if log:
        ax.set_yscale("log")
    ax.legend(frameon=False, fontsize=8)


def save(fig, name):
    fig.tight_layout()
    fig.savefig(OUT / name, dpi=200)
    plt.close(fig)
    print(f"  saved {name}")


mysql_load = load(RES / "mysql_load_insert.json")
mongo_load = load(RES / "mongodb_load_insert_many.json")
mongo_opt_load = load(RES / "mongodb_optimized_load_insert_many.json")
mysql_bench = load(PERF / "mysql_benchmark.json")
mongo_bench = load(PERF / "mongodb_benchmark.json")
mongo_opt_bench = load(PERF / "mongodb_optimized_benchmark.json")
mysql_conc = load(PERF / "mysql_concurrency.json")
mongo_opt_conc = load(PERF / "mongodb_optimized_concurrency.json")


# ---------------------------------------------------------
# 1. Data loading: per table (same 7 tables) and total (3 models)
# ---------------------------------------------------------
if mysql_load and mongo_load:
    tables = list(mysql_load["load_seconds_per_table"].keys())
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12, 4.6), gridspec_kw={"width_ratios": [3, 1.2]})
    grouped_bars(ax1, tables, [
        ("MySQL", [mysql_load["load_seconds_per_table"][t] for t in tables], C_MYSQL),
        ("MongoDB (initial model)", [mongo_load["load_seconds_per_table"].get(t, 0) for t in tables], C_MONGO),
    ], fmt="{:.3f}")
    ax1.tick_params(axis="x", rotation=20)
    style(ax1, "Seconds", "Load time per table (same tables in both)")

    names = ["MySQL", "MongoDB\ninitial"]
    totals = [mysql_load["load_seconds_total"], mongo_load["load_seconds_total"]]
    colors = [C_MYSQL, C_MONGO]
    if mongo_opt_load:
        names.append("MongoDB\noptimized")
        totals.append(mongo_opt_load["total_load_time_seconds"])
        colors.append(C_MONGO_OPT)
    bars = ax2.bar(names, totals, color=colors, width=0.6)
    label_bars(ax2, bars, "{:.3f} s")
    style(ax2, "Seconds", "Total load time")
    save(fig, "1_load_times.png")


# ---------------------------------------------------------
# 2. MAIN COMPARISON: query times MySQL vs MongoDB (all with indexes)
# ---------------------------------------------------------
rows_table = []
if mysql_bench and mongo_bench:
    series = [
        ("MySQL (indexes, median of 7)", [mysql_bench["indexed"]["queries"][q]["median_ms"] for q in QUERIES], C_MYSQL),
    ]
    if mysql_bench.get("optimized"):
        series.append(("MySQL (indexes + rewritten queries)",
                       [mysql_bench["optimized"]["queries"][q]["median_ms"] for q in QUERIES], C_MYSQL_DARK))
    series.append(("MongoDB initial (indexes, 1 run)", [mongo_bench["indexed"][q]["ms"] for q in QUERIES], C_MONGO))
    if mongo_opt_bench:
        series.append(("MongoDB optimized (embedded + indexes, 1 run)",
                       [mongo_opt_bench["indexed"][q]["ms"] for q in QUERIES], C_MONGO_OPT))

    fig, ax = plt.subplots(figsize=(12, 5.2))
    grouped_bars(ax, QUERIES, series, log=True, fmt="{:.1f}")
    style(ax, "Milliseconds (log scale)", "Query times: MySQL vs MongoDB (with indexes)")
    save(fig, "2_queries_mysql_vs_mongodb.png")

    # the same numbers as a table (CSV) + check that every system returns the same number of rows
    print("\n  Rows returned per query (must be equal in every system):")
    for q in QUERIES:
        row = {
            "query": q,
            "rows_mysql": mysql_bench["indexed"]["queries"][q]["rows"],
            "rows_mongodb": mongo_bench["indexed"][q]["rows"],
            "rows_mongodb_optimized": mongo_opt_bench["indexed"][q]["rows"] if mongo_opt_bench else "",
            "mysql_baseline_ms": mysql_bench["baseline"]["queries"][q]["median_ms"],
            "mysql_indexed_ms": mysql_bench["indexed"]["queries"][q]["median_ms"],
            "mysql_rewritten_ms": (mysql_bench["optimized"]["queries"][q]["median_ms"]
                                   if mysql_bench.get("optimized") else ""),
            "mongodb_baseline_ms": mongo_bench["baseline"][q]["ms"],
            "mongodb_indexed_ms": mongo_bench["indexed"][q]["ms"],
            "mongodb_scan_indexed": mongo_bench["indexed"][q]["plan"]["scan"],
            "mongodb_docs_examined_baseline": mongo_bench["baseline"][q]["plan"]["docs_examined"],
            "mongodb_docs_examined_indexed": mongo_bench["indexed"][q]["plan"]["docs_examined"],
        }
        if mongo_opt_bench:
            row.update({
                "mongodb_opt_baseline_ms": mongo_opt_bench["baseline"][q]["ms"],
                "mongodb_opt_indexed_ms": mongo_opt_bench["indexed"][q]["ms"],
                "mongodb_opt_scan_indexed": mongo_opt_bench["indexed"][q]["plan"]["scan"],
                "mongodb_opt_docs_examined_indexed": mongo_opt_bench["indexed"][q]["plan"]["docs_examined"],
            })
        rows_table.append(row)
        counts = {row["rows_mysql"], row["rows_mongodb"]} | ({row["rows_mongodb_optimized"]} if mongo_opt_bench else set())
        print(f"    {q}: MySQL={row['rows_mysql']}  MongoDB={row['rows_mongodb']}  "
              f"MongoDB optimized={row['rows_mongodb_optimized']}  {'OK' if len(counts) == 1 else 'DIFFERENT!'}")

    out_csv = PERF / "queries_comparison.csv"
    with open(out_csv, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows_table[0].keys()))
        writer.writeheader()
        writer.writerows(rows_table)
    print(f"  saved {out_csv.relative_to(ROOT)}\n")


# ---------------------------------------------------------
# 3. Effect of the indexes in MySQL (baseline / indexes / rewritten queries)
# ---------------------------------------------------------
if mysql_bench:
    series = [
        ("Baseline (automatic indexes only)", [mysql_bench["baseline"]["queries"][q]["median_ms"] for q in QUERIES], C_BEFORE),
        ("With the new indexes", [mysql_bench["indexed"]["queries"][q]["median_ms"] for q in QUERIES], C_MYSQL),
    ]
    if mysql_bench.get("optimized"):
        series.append(("Indexes + rewritten queries",
                       [mysql_bench["optimized"]["queries"][q]["median_ms"] for q in QUERIES], C_MYSQL_DARK))
    fig, ax = plt.subplots(figsize=(11, 4.8))
    grouped_bars(ax, QUERIES, series, log=True, fmt="{:.2f}")
    style(ax, "Milliseconds (log scale, median of 7 runs)", "MySQL: query times before and after the indexes")
    save(fig, "3_mysql_indexes_effect.png")


# ---------------------------------------------------------
# 4. Effect of the indexes in MongoDB (initial and optimized model)
# ---------------------------------------------------------
if mongo_bench:
    panels = [("MongoDB initial model", mongo_bench, C_MONGO)]
    if mongo_opt_bench:
        panels.append(("MongoDB optimized model", mongo_opt_bench, C_MONGO_OPT))
    fig, axes = plt.subplots(1, len(panels), figsize=(6.5 * len(panels), 4.8), sharey=True, squeeze=False)
    for ax, (title, bench, color) in zip(axes[0], panels):
        grouped_bars(ax, QUERIES, [
            ("Baseline (only _id / unique)", [bench["baseline"][q]["ms"] for q in QUERIES], C_BEFORE),
            ("With the new indexes", [bench["indexed"][q]["ms"] for q in QUERIES], color),
        ], log=True, fmt="{:.1f}")
        style(ax, "Milliseconds (log scale, 1 run)", title)
    save(fig, "4_mongodb_indexes_effect.png")


# ---------------------------------------------------------
# 5. Space used by the indexes (before / after)
# ---------------------------------------------------------
systems, before, after, colors = [], [], [], []
if mysql_bench:
    systems.append("MySQL")
    before.append(sum(t["index_bytes"] for t in mysql_bench["baseline"]["sizes"].values()) / 1024 ** 2)
    after.append(sum(t["index_bytes"] for t in mysql_bench["indexed"]["sizes"].values()) / 1024 ** 2)
    colors.append(C_MYSQL)
for name, bench, color in [("MongoDB initial", mongo_bench, C_MONGO),
                           ("MongoDB optimized", mongo_opt_bench, C_MONGO_OPT)]:
    if bench:
        systems.append(name)
        before.append(bench["index_storage_kb"]["baseline"] / 1024)
        after.append(bench["index_storage_kb"]["indexed"] / 1024)
        colors.append(color)
if systems:
    fig, ax = plt.subplots(figsize=(8, 4.5))
    x = range(len(systems))
    b1 = ax.bar([i - 0.2 for i in x], before, width=0.37, color=C_BEFORE)
    b2 = ax.bar([i + 0.2 for i in x], after, width=0.37, color=colors)
    label_bars(ax, b1, "before\n{:.2f} MB")
    label_bars(ax, b2, "after\n{:.2f} MB")
    ax.set_xticks(list(x))
    ax.set_xticklabels(systems)
    ax.margins(y=0.15)
    style(ax, "Megabytes", "Space used by the indexes (before / after the new indexes)")
    save(fig, "5_index_storage.png")


# ---------------------------------------------------------
# 6. Cost of the indexes on writes (MySQL)
# ---------------------------------------------------------
if mysql_bench and mysql_bench["baseline"].get("dml") and mysql_bench["indexed"].get("dml"):
    ops = list(mysql_bench["baseline"]["dml"].keys())
    fig, ax = plt.subplots(figsize=(10, 4.6))
    grouped_bars(ax, [o.replace("_", " ") for o in ops], [
        ("Baseline", [mysql_bench["baseline"]["dml"][o]["median_ms"] for o in ops], C_BEFORE),
        ("With the new indexes", [mysql_bench["indexed"]["dml"][o]["median_ms"] for o in ops], C_MYSQL),
    ], fmt="{:.3f}")
    ax.tick_params(axis="x", labelsize=8)
    style(ax, "Milliseconds per operation (median)", "MySQL: write cost before and after the new indexes")
    save(fig, "6_mysql_write_cost.png")


# ---------------------------------------------------------
# 7 to 10. Concurrency: throughput and conflicts (MySQL, MongoDB optimized)
# ---------------------------------------------------------
def concurrency_plots(result, system, conflicts, file_throughput, file_conflicts, labels=None):
    """
    result:    the JSON of a concurrency benchmark (same structure for both systems)
    conflicts: [(scenario, function(row) -> number, label), ...] for the second plot
    labels:    optional new legend labels for some scenarios
    """
    data = result["scenarios"]
    clients = sorted(int(c) for c in next(iter(data.values())).keys())

    fig, ax = plt.subplots(figsize=(9, 4.8))
    for key, (label, color, marker) in SCENARIOS.items():
        if key in data:
            label = (labels or {}).get(key, label)
            y = [statistics.median(r["throughput_ops_s"] for r in data[key][str(c)]) for c in clients]
            ax.plot(clients, y, marker=marker, markersize=7, linewidth=2, label=label, color=color)
            ax.annotate(f"{y[-1]:.0f}", (clients[-1], y[-1]), xytext=(6, 0),
                        textcoords="offset points", va="center", fontsize=8, color=TEXT)
    ax.set_xticks(clients)
    ax.set_xlabel("Concurrent clients")
    ax.legend(frameon=False, fontsize=8)
    style(ax, "Operations per second (median)", f"{system} concurrency: throughput")
    save(fig, file_throughput)

    fig, ax = plt.subplots(figsize=(9, 4.6))
    for key, value, label in conflicts:
        _, color, marker = SCENARIOS[key]
        if key in data:
            y = [statistics.median(value(r) for r in data[key][str(c)]) for c in clients]
            ax.plot(clients, y, marker=marker, markersize=7, linewidth=2, label=label, color=color)
            ax.annotate(f"{y[-1]:.0f}", (clients[-1], y[-1]), xytext=(6, 0),
                        textcoords="offset points", va="center", fontsize=8, color=TEXT)
    ax.set_xticks(clients)
    ax.set_xlabel("Concurrent clients")
    ax.legend(frameon=False, fontsize=8)
    title = "deadlocks and duplicate keys" if system == "MySQL" else "write conflicts and duplicate keys"
    style(ax, "Conflicts per run (median)", f"{system} concurrency: {title}")
    save(fig, file_conflicts)


if mysql_conc:
    concurrency_plots(mysql_conc, "MySQL", [
        ("contended_lines_first", lambda r: r["deadlocks"], "Deadlocks (lines inserted first)"),
        ("contended_stock_first", lambda r: r["deadlocks"], "Deadlocks (stock updated first)"),
        ("invoice_numbers", lambda r: r["duplicate_keys"], "Duplicate keys (invoice MAX + 1)"),
    ], "7_mysql_concurrency_throughput.png", "8_mysql_concurrency_conflicts.png")

if mongo_opt_conc:
    # MongoDB has no deadlocks: a transaction that writes a document already
    # written by another one fails at once with a write conflict and is retried
    concurrency_plots(mongo_opt_conc, "MongoDB (optimized)", [
        ("contended_lines_first", lambda r: r["write_conflicts"], "Write conflicts (order inserted first)"),
        ("contended_stock_first", lambda r: r["write_conflicts"], "Write conflicts (stock updated first)"),
        ("invoice_numbers", lambda r: r["write_conflicts"] + r["duplicate_keys"],
         "Write conflicts + duplicate keys (order number MAX + 1)"),
    ], "9_mongodb_optimized_concurrency_throughput.png", "10_mongodb_optimized_concurrency_conflicts.png",
        labels={"contended_lines_first": "Same product, order inserted first",
                "invoice_numbers": "Order number = MAX + 1"})

print("\nPlots saved in:", OUT)