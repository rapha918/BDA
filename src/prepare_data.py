import pandas as pd

df = pd.read_csv("data/Online Retail.csv")

sample = df.sample(
    n=100000,
    random_state=42
)

sample.to_csv(
    "data/processed/online_retail_100k.csv",
    index=False
)