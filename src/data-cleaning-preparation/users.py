"""
Input : data/interim/retail_sample.csv, data/processed/countries.csv,
        data/processed/locations.csv, data/interim/location_population.csv,
        data/raw/names.xlsx
Output: data/processed/users.csv   (user_id, name, location_id)
"""
import random
from pathlib import Path

import pandas as pd

from common import parse_args, read_sample, read_table, write_table


def run(a):
    df = read_sample(a)
    countries = read_table(a, "countries")
    locations = read_table(a, "locations")
    weights = pd.read_csv(Path(a.interim) / "location_population.csv")

    country_id = dict(zip(countries.name, countries.country_id))
    pop = dict(zip(weights.location_id, weights.population))
    locs_by_country = locations.groupby("country_id").location_id.apply(list)

    all_names = pd.read_excel(a.names, header=None)[0].astype(str).str.strip()
    all_names = all_names.drop_duplicates().tolist()

    uids = sorted(df.CustomerID.unique())
    rng = random.Random(a.seed)
    user_names = rng.sample(all_names, len(uids))
    home = df.groupby("CustomerID").Country.agg(lambda s: s.value_counts().idxmax())

    users = pd.DataFrame({
        "user_id": uids,
        "name": user_names,
        "location_id": [rng.choices(
            locs_by_country[country_id[home[u]]],
            weights=[pop[i] for i in locs_by_country[country_id[home[u]]]])[0]
            for u in uids],
    })
    write_table(a, "users", users)


if __name__ == "__main__":
    run(parse_args())
