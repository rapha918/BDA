"""
builds countries, locations, users, products, orders, invoices and order_lines. 
It has one function per table, called in dependency order, with a short docstring explaining each table's rules.
"""
import random

import numpy as np
import pandas as pd

from common import parse_args, read_sample, write_table


COUNTRY_ALIASES = {
    "EIRE": ["Ireland"],
    "USA": ["United States"],
    "RSA": ["South Africa"],
    "Czech Republic": ["Czechia"],
    "Channel Islands": ["Jersey", "Guernsey"],
}


#  countries
def build_countries(df):
    countries = pd.DataFrame({"name": sorted(df.Country.unique())})
    countries.insert(0, "country_id", range(1, len(countries) + 1))
    return countries


#  locations
def build_locations(a, countries):
    """
    The most populated cities (worldcities.csv) of every country in the
    sample. One row per (country, city name): the most populated one,
    because (country_id, city) is unique in the schema.
    Returns the table plus a 'population' column used later as weights
    for placing users (dropped before writing).
    """
    world = pd.read_csv(a.cities)
    world["population"] = world.population.fillna(0)
    world = (world.sort_values("population", ascending=False)
                  .drop_duplicates(["country", "city"]))   

    rows = []
    for _, c in countries.iterrows():
        names_in_world = COUNTRY_ALIASES.get(c["name"], [c["name"]])
        top = world[world.country.isin(names_in_world)].head(a.cities_per_country)
        if top.empty:
            rows.append((c["country_id"], "Unknown", None, None, 1))
        for r in top.itertuples():
            rows.append((c["country_id"], r.city, r.lat, r.lng,
                         max(float(r.population), 1.0)))

    locations = pd.DataFrame(rows, columns=["country_id", "city", "latitude",
                                            "longitude", "population"])
    locations.insert(0, "location_id", range(1, len(locations) + 1))
    return locations


#  users
def build_users(a, df, countries, locations):
    """
    name: unique first names from names.xlsx, one drawn per user (seeded).
    location_id: a city of the user's home country (the country of most of
    their orders), chosen with probability proportional to city population.
    Both assignments are synthetic: the retail dataset has no names or cities.
    """
    country_id = dict(zip(countries.name, countries.country_id))
    pop = dict(zip(locations.location_id, locations.population))
    locs_by_country = locations.groupby("country_id").location_id.apply(list)

    all_names = pd.read_excel(a.names, header=None)[0].astype(str).str.strip()
    all_names = all_names.drop_duplicates().tolist()

    uids = sorted(df.CustomerID.unique())
    rng = random.Random(a.seed)
    user_names = rng.sample(all_names, len(uids))
    home = df.groupby("CustomerID").Country.agg(lambda s: s.value_counts().idxmax())

    return pd.DataFrame({
        "user_id": uids,
        "name": user_names,
        "location_id": [rng.choices(
            locs_by_country[country_id[home[u]]],
            weights=[pop[i] for i in locs_by_country[country_id[home[u]]]])[0]
            for u in uids],
    })


#  products
def build_products(a, df):
    """
    description: most frequent description of each stock code.
    current_price: unit price on the product's most recent order line
      (latest InvoiceDate, ties broken by InvoiceNo and file order, the same
      order that gives order_lines.line_id).
    stock: not in the dataset -> synthetic random integer 1000-10000 (seeded).
    """
    desc = (df.dropna(subset=["Description"])
              .groupby("StockCode").Description
              .agg(lambda s: s.value_counts().idxmax()))
    latest = (df.sort_values(["InvoiceDate", "InvoiceNo"], kind="stable")
                .groupby("StockCode").price_cents.last())
    codes = sorted(df.StockCode.unique())
    np_rng = np.random.RandomState(a.seed)
    return pd.DataFrame({
        "stock_code": codes,
        "description": [desc.get(c, "UNKNOWN") for c in codes],
        "current_price": [round(latest[c] / 100, 2) for c in codes],
        "stock": np_rng.randint(1000, 10001, size=len(codes)),
    })


#  orders
def build_orders(df, countries):
    """
    One order per original InvoiceNo. order_id is a surrogate key numbered
    by (order_date, InvoiceNo). total_amount / total_items are the sums over
    the order's lines. Keeps the InvoiceNo column (used for invoices and
    order_lines, not written to orders.csv).
    """
    country_id = dict(zip(countries.name, countries.country_id))
    d = df.assign(line_cents=df.Quantity.astype("int64") * df.price_cents)
    orders = (d.groupby("InvoiceNo")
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
    return orders


def build_invoices(orders):
    """1 to 1 with orders: invoice_no is the original InvoiceNo."""
    return pd.DataFrame({
        "invoice_no": orders.InvoiceNo,
        "order_id": orders.order_id,
        "invoice_date": orders.order_date,
        "total_amount": orders.total_amount,
    })


#  order_lines
def build_order_lines(df, orders):
    order_id = dict(zip(orders.InvoiceNo, orders.order_id))
    d = df.sort_values(["InvoiceDate", "InvoiceNo"], kind="stable")
    return pd.DataFrame({
        "line_id": range(1, len(d) + 1),
        "order_id": d.InvoiceNo.map(order_id).values,
        "stock_code": d.StockCode.values,
        "quantity": d.Quantity.values,
        "unit_price": (d.price_cents / 100).round(2).values,
    })


#  run
def run(a):
    df = read_sample(a)

    countries = build_countries(df)
    locations = build_locations(a, countries)
    users = build_users(a, df, countries, locations)
    products = build_products(a, df)
    orders = build_orders(df, countries)
    invoices = build_invoices(orders)
    lines = build_order_lines(df, orders)

    order_cols = ["order_id", "user_id", "country_id", "order_date",
                  "canceled", "total_amount", "total_items"]
    write_table(a, "countries", countries)
    write_table(a, "locations", locations.drop(columns="population"))
    write_table(a, "users", users)
    write_table(a, "products", products)
    write_table(a, "orders", orders[order_cols])
    write_table(a, "invoices", invoices)
    write_table(a, "order_lines", lines)


if __name__ == "__main__":
    run(parse_args())
