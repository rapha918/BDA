"""
cleans the raw CSV, samples the 100,000 lines and writes data/interim/retail_sample.csv
"""
import json

import pandas as pd

from common import folder, parse_args

SAMPLE_COLUMNS = ["InvoiceNo", "StockCode", "Description", "Quantity",
                  "InvoiceDate", "UnitPrice", "CustomerID", "Country",
                  "price_cents", "canceled"]


def run(a):
    report = {}

    df = pd.read_csv(a.raw, dtype={"InvoiceNo": str, "StockCode": str,
                                   "Description": str})
    report["raw_rows"] = len(df)

    #  clean
    for c in ["InvoiceNo", "StockCode", "Description", "Country"]:
        df[c] = df[c].str.strip()
    df["StockCode"] = df["StockCode"].str.upper()    

    
    df["price_cents"] = (df.UnitPrice * 100).round().astype("int64")

    def step(name, mask_keep):
        nonlocal df
        before = len(df)
        df = df[mask_keep(df)]
        report[f"dropped_{name}"] = before - len(df)

    step("placeholder_customer", lambda d: d.CustomerID != a.placeholder_customer)
    step("bad_debt_adjustments", lambda d: ~d.InvoiceNo.str.startswith("A"))
    step("non_positive_price", lambda d: d.price_cents > 0)
    step("zero_quantity", lambda d: d.Quantity != 0)
    before = len(df)
    df = df.drop_duplicates()
    report["dropped_exact_duplicates"] = before - len(df)

    df["InvoiceDate"] = pd.to_datetime(df.InvoiceDate)
    df["canceled"] = df.InvoiceNo.str.startswith("C")
    report["clean_rows"] = len(df)
    report["clean_invoices"] = int(df.InvoiceNo.nunique())

    #  sample
    sizes = df.groupby("InvoiceNo").size()
    shuffled = sizes.sample(frac=1, random_state=a.seed)
    cum = shuffled.cumsum()
    chosen = list(shuffled[cum <= a.target].index)
    remaining = a.target - int(shuffled[cum <= a.target].sum())
    for inv, sz in shuffled[cum > a.target].sort_values(ascending=False).items():
        if remaining == 0:
            break
        if sz <= remaining:
            chosen.append(inv)
            remaining -= sz
    if remaining != 0:
        raise SystemExit(f"Could not reach exactly {a.target} lines")
    df = df[df.InvoiceNo.isin(chosen)]
    assert len(df) == a.target

    #  write
    df[SAMPLE_COLUMNS].to_csv(folder(a.interim) / "retail_sample.csv",
                              index=False, date_format="%Y-%m-%d %H:%M:%S")
    (folder(a.out) / "cleaning_report.json").write_text(json.dumps(report, indent=2))
    print(f"  retail_sample.csv: {len(df)} rows "
          f"({report['raw_rows']} raw -> {report['clean_rows']} clean)")


if __name__ == "__main__":
    run(parse_args())
