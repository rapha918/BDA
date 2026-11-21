"""
python src/data-prep/prepare_data.py
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "prepare"))

import build_tables       
import clean_retail        
import common               


STEPS = [
    ("clean + sample retail data", clean_retail),
    ("build the seven tables", build_tables),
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
