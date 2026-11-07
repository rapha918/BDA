import pandas as pd

file_path = "data/raw/Online Retail.xlsx"

df = pd.read_excel(file_path)

print("Primeiras linhas:")
print(df.head())

print("\nDimensão:")
print(df.shape)

print("\nColunas:")
print(df.columns.tolist())