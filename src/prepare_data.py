import argparse
import json
import random
from pathlib import Path

import numpy as np
import pandas as pd

SEED = 42
TARGET_LINES = 100_000


PLACEHOLDER_CUSTOMER = 15287

COUNTRY_ALIASES = {
    "EIRE": ["Ireland"],
    "USA": ["United States"],
    "RSA": ["South Africa"],
    "Czech Republic": ["Czechia"],
    "Channel Islands": ["Jersey", "Guernsey"],
}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--raw", default="data/raw/Online_Retail.csv")
    ap.add_argument("--cities", default="data/raw/worldcities.csv")
    ap.add_argument("--names", default="data/raw/names.xlsx")
    ap.add_argument("--cities-per-country", type=int, default=10)
    ap.add_argument("--out", default="data/processed")
    ap.add_argument("--target", type=int, default=TARGET_LINES)
    ap.add_argument("--seed", type=int, default=SEED)
    ap.add_argument("--placeholder-customer", type=int, default=PLACEHOLDER_CUSTOMER)
    a = ap.parse_args()

    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    report = {}

    df = pd.read_csv(a.raw, dtype={"InvoiceNo": str, "StockCode": str,
                                   "Description": str})
    report["raw_rows"] = len(df)

    for c in ["InvoiceNo", "StockCode", "Description", "Country"]:
        df[c] = df[c].str.strip()
    df["StockCode"] = df["StockCode"].str.upper()       

    def step(name, mask_keep):
        nonlocal df
        before = len(df)
        df = df[mask_keep(df)]
        report[f"dropped_{name}"] = before - len(df)

   
    df["price_cents"] = (df.UnitPrice * 100).round().astype("int64")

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
    df = df[df.InvoiceNo.isin(chosen)].copy()
    assert len(df) == a.target

   

    countries = pd.DataFrame({"name": sorted(df.Country.unique())})
    countries.insert(0, "country_id", range(1, len(countries) + 1))
    country_id = dict(zip(countries.name, countries.country_id))



    world = pd.read_csv(a.cities)
    world["population"] = world.population.fillna(0)
    world = (world.sort_values("population", ascending=False)
                  .drop_duplicates(["country", "city"]))  
    loc_rows, pop = [], {}
    for _, c in countries.iterrows():
        names_in_world = COUNTRY_ALIASES.get(c["name"], [c["name"]])
        top = (world[world.country.isin(names_in_world)]
               .head(a.cities_per_country))
        if top.empty:
            loc_rows.append((c["country_id"], "Unknown", None, None, 1))
        for r in top.itertuples():
            loc_rows.append((c["country_id"], r.city, r.lat, r.lng,
                             max(float(r.population), 1.0)))
    locations = pd.DataFrame(loc_rows, columns=["country_id", "city",
                                                "latitude", "longitude", "pop"])
    locations.insert(0, "location_id", range(1, len(locations) + 1))
    pop = dict(zip(locations.location_id, locations["pop"]))
    locations = locations.drop(columns="pop")

   
    all_names = pd.read_excel(a.names, header=None)[0].astype(str).str.strip()
    all_names = all_names.drop_duplicates().tolist()
    uids = sorted(df.CustomerID.unique())
    rng = random.Random(a.seed)
    user_names = rng.sample(all_names, len(uids))
    home = df.groupby("CustomerID").Country.agg(lambda s: s.value_counts().idxmax())
    locs_by_country = locations.groupby("country_id").location_id.apply(list)
    users = pd.DataFrame({
        "user_id": uids,
        "name": user_names,
        "location_id": [rng.choices(
            locs_by_country[country_id[home[u]]],
            weights=[pop[i] for i in locs_by_country[country_id[home[u]]]])[0]
            for u in uids],
    })


    desc = (df.dropna(subset=["Description"])
              .groupby("StockCode").Description
              .agg(lambda s: s.value_counts().idxmax()))
    codes = sorted(df.StockCode.unique())
    np_rng = np.random.RandomState(a.seed)
    products = pd.DataFrame({
        "stock_code": codes,
        "description": [desc.get(c, "UNKNOWN") for c in codes],
        "stock": np_rng.randint(1000, 10001, size=len(codes)),
    })

  
    df["line_cents"] = df.Quantity.astype("int64") * df.price_cents
    g = df.groupby("InvoiceNo")
    orders = g.agg(user_id=("CustomerID", "first"),
                   country=("Country", "first"),
                   order_date=("InvoiceDate", "min"),
                   canceled=("canceled", "first"),
                   total_cents=("line_cents", "sum"),
                   total_items=("Quantity", "sum")).reset_index()
    orders = orders.sort_values(["order_date", "InvoiceNo"]).reset_index(drop=True)
    orders.insert(0, "order_id", range(1, len(orders) + 1))
    orders["country_id"] = orders.country.map(country_id)
    orders["total_amount"] = (orders.total_cents / 100).round(2)
    orders["canceled"] = orders.canceled.astype(int)

    invoices = pd.DataFrame({
        "invoice_no": orders.InvoiceNo,
        "order_id": orders.order_id,
        "invoice_date": orders.order_date,
        "total_amount": orders.total_amount,
    })
    order_id = dict(zip(orders.InvoiceNo, orders.order_id))

  
    df = df.sort_values(["InvoiceDate", "InvoiceNo"], kind="stable")
    lines = pd.DataFrame({
        "line_id": range(1, len(df) + 1),
        "order_id": df.InvoiceNo.map(order_id).values,
        "stock_code": df.StockCode.values,
        "quantity": df.Quantity.values,
        "unit_price": (df.price_cents / 100).round(2).values,
    })

    orders_out = orders[["order_id", "user_id", "country_id", "order_date",
                         "canceled", "total_amount", "total_items"]]


    fmt = "%Y-%m-%d %H:%M:%S"
    for name, t in [("countries", countries), ("locations", locations),
                    ("users", users),
                    ("products", products), ("orders", orders_out),
                    ("invoices", invoices), ("order_lines", lines)]:
        t.to_csv(out / f"{name}.csv", index=False, date_format=fmt)
        report[f"rows_{name}"] = len(t)

    (out / "cleaning_report.json").write_text(json.dumps(report, indent=2))
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
