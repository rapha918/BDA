import pandas as pd

file_path = "data/raw/Online Retail.xlsx"

df = pd.read_excel(file_path)

print("Primeiras linhas:")
print(df.head())

print("\nDimensão:")
print(df.shape)

print("\nColunas:")
print(df.columns.tolist())

print("\nValores em falta:")
print(df.isnull().sum())

print("\nNúmero de faturas:")
print(df["InvoiceNo"].nunique())

print("\nNúmero de produtos:")
print(df["StockCode"].nunique())

print("\nNúmero de clientes:")
print(df["CustomerID"].nunique())

print("\nTipos de dados:")
print(df.dtypes)

print("\nValores mais frequentes de CustomerID:")
print(df["CustomerID"].value_counts(dropna=False).head(10))

print("\nCustomerID iguais a zero:")
print((df["CustomerID"] == 0).sum())

print("\nFaturas de cancelamento:")
print(df["InvoiceNo"].astype(str).str.startswith("C").sum())

print("\nQuantidades negativas:")
print((df["Quantity"] < 0).sum())

print("\nPreços iguais ou inferiores a zero:")
print((df["UnitPrice"] <= 0).sum())

print("\nDescrições em falta:")
print(df[df["Description"].isna()].head())