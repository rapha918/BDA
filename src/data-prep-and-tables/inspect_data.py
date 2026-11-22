
import pandas as pd

# Load datasets
df = pd.read_csv("data/raw/Online_Retail.csv")
names_df = pd.read_excel("data/raw/names.xlsx", header=None, names=["name"])
locations_df = pd.read_csv("data/raw/worldcities.csv")


# ==========================
# DATASET OVERVIEW
# ==========================

for name, dataset in [
    ("ONLINE RETAIL", df),
    ("NAMES", names_df),
    ("WORLD CITIES", locations_df)
]:
    print(f"\n========== {name} ==========")
    print("First rows:")
    print(dataset.head())
    print("Dimensions:", dataset.shape)
    print("Columns:", dataset.columns.tolist())


# ==========================
# DATA QUALITY
# ==========================

print("\n========== DATA QUALITY ==========")

for name, dataset in [
    ("ONLINE RETAIL", df),
    ("NAMES", names_df),
    ("WORLD CITIES", locations_df)
]:
    print(f"\n{name}")
    print("Null values:")
    print(dataset.isnull().sum())
    print("Empty values:", dataset.eq("").sum().sum())
    print("Duplicate rows:", dataset.duplicated().sum())


# ==========================
# DATASET COMPATIBILITY
# ==========================

customer_ids = df["CustomerID"].dropna().unique()
unique_names = names_df["name"].dropna().str.strip().unique()

retail_countries = set(df["Country"].dropna().unique())
world_countries = set(locations_df["country"].dropna().unique())

print("\n========== CUSTOMER MATCHING ==========")
print("Unique Customer IDs:", len(customer_ids))
print("Unique available names:", len(unique_names))
print("Enough names:", len(unique_names) >= len(customer_ids))


print("\n========== COUNTRY MATCHING ==========")
print("Online Retail countries:", len(retail_countries))
print("World Cities countries:", len(world_countries))

print("Exact matches:", len(retail_countries & world_countries))
print("Unmatched countries:")
print(sorted(retail_countries - world_countries))
