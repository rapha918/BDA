# BDA — Online Retail Database

This project compares **MySQL** and **MongoDB** using an Online Retail dataset. It prepares a reproducible retail dataset, loads it into relational and document models, runs equivalent queries and modifications, and measures loading, transaction, and concurrency behavior.

## Repository layout

- `data/raw/` — source dataset, city data, and synthetic names
- `data/interim/` — cleaned 100,000-line sample
- `data/processed/` — final CSV tables used by MySQL and MongoDB
- `sql/mysql_schema.sql` — MySQL database and table definitions
- `queries/` — MySQL SQL queries, operations, transactions, and query variants
- `src/data-prep-and-tables/` — cleaning and table-generation pipeline
- `src/mysql/` — MySQL loading and validation scripts
- `src/mongodb/` — baseline document model scripts
- `src/mongodb_optimized/` — embedded/optimized document model scripts
- `benchmarks/` — MySQL index and concurrency benchmarks
- `results/` — generated JSON, CSV, plans, summaries, and plots
- `documents/` — reports and model diagrams

## Prerequisites

- Linux, macOS, or Windows with Python 3.10 or newer
- Python packages: `pandas`, `numpy`, `openpyxl`, `mysql-connector-python`, `pymongo`, and `matplotlib`
- A running MySQL 8 server
- A running MongoDB server (MongoDB 6 or newer recommended)

Create and activate a virtual environment:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install pandas numpy openpyxl mysql-connector-python pymongo matplotlib
```

On Windows PowerShell, activate the environment with:

```powershell
.venv\Scripts\Activate.ps1
```

## Required input files

The repository already uses these files under `data/raw/`:

- `Online_Retail.csv`
- `worldcities.csv`
- `names.xlsx`

`names.xlsx` must contain one name per row in its first column. Keep the source files in `data/raw/` unless custom paths are provided.

## Database setup

Both database engines should use their default local endpoints unless you change the scripts or environment.

### MySQL

Start MySQL and create credentials that can create and drop the `online_retail` database. The scripts read these environment variables:

| Variable | Default | Meaning |
|---|---:|---|
| `MYSQL_HOST` | `localhost` | MySQL host |
| `MYSQL_PORT` | `3306` | MySQL port |
| `MYSQL_USER` | `root` | MySQL username |
| `MYSQL_PASSWORD` | empty | MySQL password |
| `MYSQL_DATABASE` | `online_retail` | Database name |

Set environment variables in Linux/macOS:

```bash
export MYSQL_HOST=localhost
export MYSQL_PORT=3306
export MYSQL_USER=root
export MYSQL_PASSWORD='your-password'
export MYSQL_DATABASE=online_retail
```

Set environment variables in Windows PowerShell:

```powershell
$env:MYSQL_HOST="localhost"
$env:MYSQL_PORT="3306"
$env:MYSQL_USER="root"
$env:MYSQL_PASSWORD="your-password"
$env:MYSQL_DATABASE="online_retail"
```

If using `--method load_data`, enable MySQL client/server local file loading. For example:

```sql
SET GLOBAL local_infile = 1;
```

### MongoDB

The Python scripts expect MongoDB at:

```text
mongodb://localhost:27017/
```

For the ordinary baseline and optimized workflows, no authentication is configured. If your MongoDB uses authentication or a remote URI, update the `MONGO_URI` constants in the scripts under `src/mongodb/` and `src/mongodb_optimized/`.

MongoDB transaction scripts require a **replica set** even when they run on a local machine. A standalone server cannot start transactions. Configure and run a single-node replica set if you need to execute `transactions_mongodb.py` or `transactions.py`.

## Run the complete workflow

Run every command from the project root.

### 1. Generate and clean the data

```bash
python src/data-prep-and-tables/prepare_data.py
```

This creates:

- `data/interim/retail_sample.csv`
- `data/processed/countries.csv`
- `data/processed/locations.csv`
- `data/processed/users.csv`
- `data/processed/products.csv`
- `data/processed/orders.csv`
- `data/processed/invoices.csv`
- `data/processed/order_lines.csv`
- `data/processed/cleaning_report.json`

Useful options:

```bash
python src/data-prep-and-tables/prepare_data.py --target 100000 --seed 42
python src/data-prep-and-tables/prepare_data.py --help
```

### 2. Load and validate MySQL


```bash
python src/mysql/load_mysql.py --method insert
```

The script defines `insert` as the default. 

For MySQL `LOAD DATA LOCAL INFILE`, use:

```bash
python src/mysql/load_mysql.py --method load_data
```

This recreates the MySQL schema, loads all CSV files, validates foreign keys and totals, and writes `results/mysql_load_insert.json`.

### 3. Run MySQL queries

```bash
python src/mysql/run_queries_mysql.py
```

Options:

```bash
python src/mysql/run_queries_mysql.py --repeat 5
python src/mysql/run_queries_mysql.py --only 1 3 5
python src/mysql/run_queries_mysql.py --help
```

### 4. Run MySQL modifications

```bash
python src/mysql/run_operations_mysql.py
```

By default, modifications are rolled back. Add `--commit` only when you intentionally want to persist changes:

```bash
python src/mysql/run_operations_mysql.py --commit
python src/mysql/run_operations_mysql.py --only 1 2
```

### 5. Run MySQL transactions

```bash
python src/mysql/run_transactions_mysql.py
```

Add `--commit` only for scenarios that should persist their changes:

```bash
python src/mysql/run_transactions_mysql.py --only 1 2
python src/mysql/run_transactions_mysql.py --commit
```

### 6. Run MySQL benchmarks

After loading MySQL, run index/query/DML benchmarks:

```bash
python benchmarks/mysql_benchmark.py
```

Control repetitions and workload size:

```bash
python benchmarks/mysql_benchmark.py --repeat 9 --dml-ops 3000
```

Apply or remove the benchmark indexes explicitly:

```bash
python benchmarks/mysql_benchmark.py --indexes apply
python benchmarks/mysql_benchmark.py --indexes drop
```

Run the concurrency benchmark:

```bash
python benchmarks/mysql_concurrency.py
python benchmarks/mysql_concurrency.py --clients 1 5 10 20 --repeat 5
```

## Baseline MongoDB workflow

Create and populate the collections:

```bash
python src/mongodb/create_mongodb_collections.py
python src/mongodb/load_mongodb.py
```

Run baseline queries and operations:

```bash
python src/mongodb/run_queries_mongodb.py
python src/mongodb/insert_update_delete_operations_mongodb.py
```

Run the baseline benchmark and concurrency test:

```bash
python src/mongodb/benchmark_mongodb.py
python src/mongodb/concurrency_mongodb.py
```

Run validation tests:

```bash
python src/mongodb/test_mongodb_validation.py
```

Transaction demonstration:

```bash
python src/mongodb/transactions_mongodb.py
```

This script expects a MongoDB replica set for transaction support.

## Optimized MongoDB workflow

The optimized model embeds order items and invoice details into order documents, while retaining independent country, location, user, and product collections.

```bash
python src/mongodb_optimized/create_collections.py
python src/mongodb_optimized/load_data.py
python src/mongodb_optimized/queries.py
python src/mongodb_optimized/operations.py
python src/mongodb_optimized/concurrency_optimized.py
python src/mongodb_optimized/transactions.py
python src/mongodb_optimized/benchmark_mongo_optimized.py
python src/mongodb_optimized/benchmark_concurrency_optimized.py
```

The optimized scripts write their timing and validation results to `results/`, including:

- `mongodb_optimized_load_insert_many.json`
- `mongodb_optimized_modification_times.json`
- `mongodb_optimized_transaction_results.json`

## Compare results and generate plots

After loading MySQL and baseline MongoDB:

```bash
python src/compare_loads.py
```

Generate plots from the benchmark and result files:

```bash
python src/generate_plots.py
```

Plots are saved under `results/plots/`.

## SQL and script reference

| Area | Command or file |
|---|---|
| Data cleaning | `python src/data-prep-and-tables/prepare_data.py` |
| MySQL schema | `mysql < sql/mysql_schema.sql` or `python src/mysql/load_mysql.py` |
| MySQL queries | `queries/mysql_queries.sql` |
| MySQL operations | `queries/mysql_operations.sql` |
| MySQL transactions | `queries/mysql_transactions.sql` |
| Index definitions | `benchmarks/mysql_indexes.sql` |
| Optimized SQL variants | `benchmarks/mysql_query_optimizations.sql` |
| MongoDB baseline collections | `src/mongodb/create_mongodb_collections.py` |
| MongoDB optimized collections | `src/mongodb_optimized/create_collections.py` |

## Resetting the databases

Both loaders recreate their databases or collections.

- MySQL: run `python src/mysql/load_mysql.py` again. The loader recreates `online_retail` from `sql/mysql_schema.sql`.
- Baseline MongoDB: rerun `src/mongodb/create_mongodb_collections.py`, then `src/mongodb/load_mongodb.py`.
- Optimized MongoDB: rerun `src/mongodb_optimized/create_collections.py`, then `src/mongodb_optimized/load_data.py`.

For a clean data rerun, delete or regenerate the files under `data/interim/` and `data/processed/` with `prepare_data.py`.


## Output locations

- Processed CSV and the cleaning report: `data/processed/`
- MySQL loads, operations, queries, transactions, and benchmarks: `results/`
- MongoDB loads and experiments: `results/`
- Performance plans and summaries: `results/performance/`
- Generated plots: `results/plots/`
