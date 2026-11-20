"""
Runs every data-preparation step in order. Same as running the files in
src/prepare/ one by one from the project root.

Usage:  python src/data-preparation/prepare_data.py
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "prepare"))

import clean_retail         
import common               
import countries          
import invoices         
import locations        
import order_lines  
import orders         
import products   
import users         

# order matters
STEPS = [
    ("clean + sample retail data", clean_retail),
    ("countries", countries),
    ("locations", locations),
    ("users", users),
    ("products", products),
    ("orders", orders),
    ("invoices", invoices),
    ("order_lines", order_lines),
]
TABLES = ["countries", "locations", "users", "products",
          "orders", "invoices", "order_lines"]


def main():
    a = common.parse_args()
    for title, module in STEPS:
        print(f"[{title}]")
        module.run(a)

    report_path = Path(a.out) / "cleaning_report.json"
    report = json.loads(report_path.read_text())
    for t in TABLES:
        report[f"rows_{t}"] = sum(1 for _ in open(Path(a.out) / f"{t}.csv",
                                                  encoding="utf-8")) - 1
    report_path.write_text(json.dumps(report, indent=2))
    print(f"\nDone. Report: {report_path}")


if __name__ == "__main__":
    main()
