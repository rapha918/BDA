import json
from pathlib import Path
import statistics
import matplotlib.pyplot as plt

OUT = Path("results/plots")
OUT.mkdir(parents=True, exist_ok=True)

# ---------------------------------------------------------
# 1. Data Ingestion: MySQL vs MongoDB 
# ---------------------------------------------------------
tables = ["countries", "locations", "users", "products", "orders", "invoices", "order_lines"]
mysql_t = [0.007, 0.013, 0.026, 0.046, 0.103, 0.074, 1.774]
mongo_t = [0.027, 0.017, 0.028, 0.046, 0.105, 0.109, 1.198]

x = range(len(tables))
w = 0.38
fig, ax = plt.subplots(figsize=(9, 4.5))
ax.bar([i - w/2 for i in x], mysql_t, width=w, label="MySQL (Total: 2.044s)", color="#2b5c8f")
ax.bar([i + w/2 for i in x], mongo_t, width=w, label="MongoDB (Total: 1.531s)", color="#2e8b57")
ax.set_xticks(list(x))
ax.set_xticklabels(tables, rotation=20)
ax.set_ylabel("Loading time (seconds)")
ax.set_title("Loading Time Comparison: MySQL vs. MongoDB")
ax.legend()
ax.grid(axis="y", linestyle="--", alpha=0.4)
fig.tight_layout()
fig.savefig(OUT / "1_ingestion_comparison.png", dpi=200)
plt.close(fig)

# ---------------------------------------------------------
# 2. MongoDB Inicial (Baseline vs Indexed) + Otimizado
# ---------------------------------------------------------
queries = ["Q1", "Q2", "Q3", "Q4", "Q5", "Q6", "Q7"]
mongo_base = [4.51, 1.81, 12.16, 152.89, 151771.04, 6.83, 3.41]
mongo_idx  = [2.36, 1.57, 10.46, 229.86, 1021.29, 7.46, 1.72]
mongo_opt  = [7.60, 2.50, 4.20, 13.50, 187.00, 12.80, 4.10]

x = range(len(queries))
w = 0.27
fig, ax = plt.subplots(figsize=(9.5, 4.8))
ax.bar([i - w for i in x], mongo_base, width=w, label="MongoDB Baseline (without indices)", color="#c0392b")
ax.bar(list(x), mongo_idx, width=w, label="MongoDB Inicial (with indices)", color="#e67e22")
ax.bar([i + w for i in x], mongo_opt, width=w, label="Optimized MongoDB (embedded + indexes)", color="#27ae60")
ax.set_yscale("log")  
ax.set_xticks(list(x))
ax.set_xticklabels(queries)
ax.set_ylabel("Execution Time (ms — log scale)")
ax.set_title("Performance of Queries Q1–Q7 in MongoDB (Baseline vs. Indexed vs. Optimized)")
ax.legend()
ax.grid(axis="y", linestyle="--", alpha=0.4)
fig.tight_layout()
fig.savefig(OUT / "2_mongodb_queries_performance.png", dpi=200)
plt.close(fig)

# ---------------------------------------------------------
# 3 & 4. Concorrência MySQL (lê results/performance/mysql_concurrency.json)
# ---------------------------------------------------------
conc_path = Path("results/performance/mysql_concurrency.json")
if conc_path.exists():
    data = json.loads(conc_path.read_text(encoding="utf-8"))["scenarios"]
    clients = [1, 5, 10, 20]

    # Gráfico 3: Throughput (ops/s) nos 4 cenários de escrita
    fig, ax = plt.subplots(figsize=(9, 4.8))
    labels = {
        "uncontended": "No contention (own products)",
        "contended_stock_first": "Contended product (stock first)",
        "contended_lines_first": "Contended product (lines first)",
        "invoice_numbers": "MAX invoice + 1 (collisions)"
    }
    for key, label in labels.items():
        y = [statistics.median(r["throughput_ops_s"] for r in data[key][str(c)]) for c in clients]
        ax.plot(clients, y, marker="o", linewidth=2, label=label)
    ax.set_xticks(clients)
    ax.set_xlabel("Concurrent Clients")
    ax.set_ylabel("Median Throughput (ops/s)")
    ax.set_title("MySQL Concurrency: Throughput (ops/s) by Number of Clients")
    ax.legend()
    ax.grid(True, linestyle="--", alpha=0.4)
    fig.tight_layout()
    fig.savefig(OUT / "3_mysql_concurrency_throughput.png", dpi=200)
    plt.close(fig)

    # Gráfico 4: Deadlocks / Duplicate Keys / Retries sob concorrência
    fig, ax = plt.subplots(figsize=(9, 4.5))
    dl_lines = [statistics.median(r["deadlocks"] for r in data["contended_lines_first"][str(c)]) for c in clients]
    dl_stock = [statistics.median(r["deadlocks"] for r in data["contended_stock_first"][str(c)]) for c in clients]
    dup_inv  = [statistics.median(r["duplicate_keys"] for r in data["invoice_numbers"][str(c)]) for c in clients]

    ax.plot(clients, dl_lines, marker="s", linewidth=2, label="Deadlocks (contended_lines_first)", color="#c0392b")
    ax.plot(clients, dl_stock, marker="o", linewidth=2, label="Deadlocks (contended_stock_first)", color="#27ae60")
    ax.plot(clients, dup_inv, marker="^", linewidth=2, label="Duplicate Keys (invoice MAX + 1)", color="#8e44ad")
    ax.set_xticks(clients)
    ax.set_xlabel("Concurrent Clients")
    ax.set_ylabel("Median Conflicts per Execution")
    ax.set_title("MySQL Concurrency: Deadlocks and Key Collisions")
    ax.legend()
    ax.grid(True, linestyle="--", alpha=0.4)
    fig.tight_layout()
    fig.savefig(OUT / "4_mysql_concurrency_conflicts.png", dpi=200)
    plt.close(fig)

print("Plots saved in:", OUT.resolve())