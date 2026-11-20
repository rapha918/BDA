"""
Input : data/interim/retail_sample.csv, data/processed/countries.csv
Output: data/processed/orders.csv
        (order_id, user_id, country_id, order_date, canceled,
         total_amount, total_items)
        data/interim/order_keys.csv   (order_id <-> original InvoiceNo)
"""
import pandas as pd

from common import folder, parse_args, read_sample, read_table, write_table


def run(a):
    df = read_sample(a)
    countries = read_table(a, "countries")
    country_id = dict(zip(countries.name, countries.country_id))

    df["line_cents"] = df.Quantity.astype("int64") * df.price_cents
    orders = (df.groupby("InvoiceNo")
                .agg(user_id=("CustomerID", "first"),
                     country=("Country", "first"),
                     order_date=("InvoiceDate", "min"),
                     canceled=("canceled", "first"),
                     total_cents=("line_cents", "sum"),
                     total_items=("Quantity", "sum"))
                .reset_index())
    orders = orders.sort_values(["order_date", "InvoiceNo"]).reset_index(drop=True)
    orders.insert(0, "order_id", range(1, len(orders) + 1))
    orders["country_id"] = orders.country.map(country_id)
    orders["total_amount"] = (orders.total_cents / 100).round(2)
    orders["canceled"] = orders.canceled.astype(int)

    orders[["order_id", "InvoiceNo"]].rename(columns={"InvoiceNo": "invoice_no"}) \
        .to_csv(folder(a.interim) / "order_keys.csv", index=False)
    write_table(a, "orders", orders[["order_id", "user_id", "country_id",
                                     "order_date", "canceled",
                                     "total_amount", "total_items"]])


if __name__ == "__main__":
    run(parse_args())
