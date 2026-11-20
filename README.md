# BDA 2026/2027 - Goal 2 (MySQL part)
```bash

python src/data-cleaning-preparation/prepare_data.py
python src/load_mysql.py                # create schema, load, verify
```
`load_data` needs `SET GLOBAL local_infile = 1;` on the server. Run from the project root.
Each run writes `results/mysql_load_<method>.json` (timings, counts, fingerprint).

## Cleaning / transformation (see data/processed/cleaning_report.json)
- Dropped 135,101 rows of customer 15287: in this copy of the CSV every missing CustomerID was filled with 15287, so it is a placeholder, not a real customer.
- Dropped rows with UnitPrice <= 0.00 after rounding to 2 decimals (44) and exact duplicate rows (5,225); StockCode upper-cased.
- Sampled whole invoices (seed 42) so the result is exactly 100,000 order_lines with correct order totals.
- order_date = first InvoiceDate of the invoice; canceled = InvoiceNo starts with 'C' (negative quantities kept).
- products.stock is not in the dataset: it is synthetic (random 1000-10000, fixed seed).
- users.name: first names from `data/raw/names.xlsx` (18,239 unique names), one drawn per user with a fixed seed.
- LOCATIONS: the 10 most populated cities per country from `data/raw/worldcities.csv` (city, latitude, longitude). Dataset country names are mapped to the file's names (EIRE -> Ireland, USA -> United States, RSA -> South Africa, Czech Republic -> Czechia, Channel Islands -> Jersey/Guernsey). 'Unspecified' and 'European Community' are not places: one 'Unknown' location each, NULL coordinates.
- Each user is placed in a city of their home country (most frequent order country), chosen with probability proportional to city population.