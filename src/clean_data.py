
import pandas as pd
import os

# Load datasets
df = pd.read_csv("data/Online Retail.csv")
names_df = pd.read_excel("data/names.xlsx", header=None, names=["name"])
locations_df = pd.read_csv("data/worldcities.csv")


# ==========================
# CLEAN NAMES
# ==========================

names_df["name"] = names_df["name"].str.strip()

names_df = names_df.dropna(subset=["name"])
names_df = names_df[names_df["name"] != ""]
names_df = names_df.drop_duplicates(subset=["name"])

customer_count = df["CustomerID"].nunique()

names_df = names_df.head(customer_count).reset_index(drop=True)

print("\n========== CLEAN NAMES ==========")
print("Names after cleaning:", len(names_df))


# ==========================
# CLEAN WORLD CITIES
# ==========================

country_mapping = {
    "Czech Republic": "Czechia",
    "EIRE": "Ireland",
    "RSA": "South Africa",
    "USA": "United States"
}

retail_countries = set(df["Country"].dropna().unique())

retail_countries = {
    country_mapping.get(country, country)
    for country in retail_countries
}

excluded_countries = ["European Community", "Unspecified", "Channel Islands"]

retail_countries -= set(excluded_countries)

locations_df["country"] = locations_df["country"].str.strip()
locations_df["city"] = locations_df["city"].str.strip()

clean_locations = locations_df[
    locations_df["country"].isin(retail_countries)
].copy()

clean_locations = clean_locations.dropna(
    subset=["city", "lat", "lng", "country"]
)

clean_locations = clean_locations[
    (clean_locations["city"] != "") &
    (clean_locations["country"] != "")
]

clean_locations = clean_locations.drop_duplicates(
    subset=["city", "country", "lat", "lng"]
)

clean_locations = clean_locations[
    ["city", "lat", "lng", "country"]
].reset_index(drop=True)

clean_locations.insert(
    0, "location_id", range(1, len(clean_locations) + 1)
)

print("\n========== CLEAN WORLD CITIES ==========")
print("Cities after cleaning:", len(clean_locations))
print("Countries after cleaning:", clean_locations["country"].nunique())


# ==========================
# SAVE DATASETS
# ==========================

os.makedirs("data/processed", exist_ok=True)

names_df.to_csv(
    "data/processed/clean_names.csv",
    index=False
)

clean_locations.to_csv(
    "data/processed/clean_locations.csv",
    index=False
)

print("\nDatasets saved successfully.")
