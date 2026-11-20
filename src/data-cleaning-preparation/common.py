"""
  data/interim/    intermediate files (cleaned sample, key maps)
  data/processed/  final CSVs, one per table (loaded into MySQL and MongoDB)
"""
import argparse
from pathlib import Path

import pandas as pd

SEED = 42
TARGET_LINES = 100_000


PLACEHOLDER_CUSTOMER = 15287

DATE_FMT = "%Y-%m-%d %H:%M:%S"


def build_parser():
    ap = argparse.ArgumentParser()
    ap.add_argument("--raw", default="data/raw/Online_Retail.csv")
    ap.add_argument("--cities", default="data/raw/worldcities.csv")
    ap.add_argument("--names", default="data/raw/names.xlsx")
    ap.add_argument("--cities-per-country", type=int, default=10)
    ap.add_argument("--interim", default="data/interim")
    ap.add_argument("--out", default="data/processed")
    ap.add_argument("--target", type=int, default=TARGET_LINES)
    ap.add_argument("--seed", type=int, default=SEED)
    ap.add_argument("--placeholder-customer", type=int, default=PLACEHOLDER_CUSTOMER)
    return ap


def parse_args(argv=None):
    return build_parser().parse_args(argv)


def folder(path):
    p = Path(path)
    p.mkdir(parents=True, exist_ok=True)
    return p


def read_sample(a):
    """Cleaned 100k-line sample written by clean_retail.py."""
    return pd.read_csv(
        Path(a.interim) / "retail_sample.csv",
        dtype={"InvoiceNo": str, "StockCode": str, "Description": str,
               "Country": str, "CustomerID": "int64", "Quantity": "int64",
               "price_cents": "int64", "canceled": bool},
        keep_default_na=False, na_values=[""],
        parse_dates=["InvoiceDate"],
    )


def read_table(a, name, **kwargs):
    """Read a processed table written by an earlier step."""
    kwargs.setdefault("keep_default_na", False)
    return pd.read_csv(Path(a.out) / f"{name}.csv", **kwargs)


def write_table(a, name, df):
    df.to_csv(folder(a.out) / f"{name}.csv", index=False, date_format=DATE_FMT)
    print(f"  {name}.csv: {len(df)} rows")
