"""
Input : data/processed/orders.csv, data/interim/order_keys.csv
Output: data/processed/invoices.csv
        (invoice_no, order_id, invoice_date, total_amount)
"""
from pathlib import Path

import pandas as pd

from common import parse_args, read_table, write_table


def run(a):
    orders = read_table(a, "orders", dtype=str)
    keys = pd.read_csv(Path(a.interim) / "order_keys.csv", dtype=str,
                       keep_default_na=False)
    m = orders.merge(keys, on="order_id", how="left")
    invoices = pd.DataFrame({
        "invoice_no": m.invoice_no,
        "order_id": m.order_id,
        "invoice_date": m.order_date,
        "total_amount": m.total_amount,
    })
    write_table(a, "invoices", invoices)


if __name__ == "__main__":
    run(parse_args())
