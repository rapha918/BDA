"""
Input : data/processed/countries.csv, data/raw/worldcities.csv
Output: data/processed/locations.csv
        (location_id, country_id, city, latitude, longitude)
        data/interim/location_population.csv   (used by users.py as weights)
"""
import pandas as pd

from common import folder, parse_args, read_table, write_table


COUNTRY_ALIASES = {
    "EIRE": ["Ireland"],
    "USA": ["United States"],
    "RSA": ["South Africa"],
    "Czech Republic": ["Czechia"],
    "Channel Islands": ["Jersey", "Guernsey"],
}


def run(a):
    countries = read_table(a, "countries")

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

    locations[["location_id", "population"]].to_csv(
        folder(a.interim) / "location_population.csv", index=False)
    write_table(a, "locations", locations.drop(columns="population"))


if __name__ == "__main__":
    run(parse_args())
