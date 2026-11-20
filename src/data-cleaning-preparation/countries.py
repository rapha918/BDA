"""
Input : data/interim/retail_sample.csv
Output: data/processed/countries.csv   (country_id, name)
"""
import pandas as pd

from common import parse_args, read_sample, write_table


def run(a):
    df = read_sample(a)
    countries = pd.DataFrame({"name": sorted(df.Country.unique())})
    countries.insert(0, "country_id", range(1, len(countries) + 1))
    write_table(a, "countries", countries)


if __name__ == "__main__":
    run(parse_args())
