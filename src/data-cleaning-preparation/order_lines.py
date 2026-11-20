"""
Input : data/interim/retail_sample.csv, data/interim/order_keys.csv
Output: data/processed/order_lines.csv
        (line_id, order_id, stock_code, quantity, unit_price)
"""
from pathlib import Path

import pandas as pd

from common import parse_args, read_sample, write_table


def run(a):
    df = read_sample(a)
    keys = pd.read_csv(Path(a.interim) / "order_keys.csv",
                       dtype={"invoice_no": str}, keep_default_na=False)
    order_id = dict(zip(keys.invoice_no, keys.order_id))

    df = df.sort_values(["InvoiceDate", "InvoiceNo"], kind="stable")
    lines = pd.DataFrame({
        "line_id": range(1, len(df) + 1),
        "order_id": df.InvoiceNo.map(order_id).values,
        "stock_code": df.StockCode.values,
        "quantity": df.Quantity.values,
        "unit_price": (df.price_cents / 100).round(2).values,
    })
    write_table(a, "order_lines", lines)


if __name__ == "__main__":
    run(parse_args())
