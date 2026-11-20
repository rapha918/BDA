"""
Input : data/interim/retail_sample.csv
Output: data/processed/products.csv   (stock_code, description, current_price, stock)
"""
import numpy as np
import pandas as pd

from common import parse_args, read_sample, write_table


def run(a):
    df = read_sample(a)
    desc = (df.dropna(subset=["Description"])
              .groupby("StockCode").Description
              .agg(lambda s: s.value_counts().idxmax()))
    latest = (df.sort_values(["InvoiceDate", "InvoiceNo"], kind="stable")
                .groupby("StockCode").price_cents.last())
    codes = sorted(df.StockCode.unique())
    np_rng = np.random.RandomState(a.seed)
    products = pd.DataFrame({
        "stock_code": codes,
        "description": [desc.get(c, "UNKNOWN") for c in codes],
        "current_price": [round(latest[c] / 100, 2) for c in codes],
        "stock": np_rng.randint(1000, 10001, size=len(codes)),
    })
    write_table(a, "products", products)


if __name__ == "__main__":
    run(parse_args())
