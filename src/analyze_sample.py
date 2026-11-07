import pandas as pd

df = pd.read_csv("data/processed/online_retail_100k.csv")

print("DIMENSÃO:")
print(df.shape)

print("\nVALORES EM FALTA:")
print(df.isnull().sum())

print("\nNÚMERO DE FATURAS:")
print(df["InvoiceNo"].nunique())

print("\nNÚMERO DE PRODUTOS:")
print(df["StockCode"].nunique())

print("\nNÚMERO DE CLIENTES:")
print(df["CustomerID"].nunique())

print("\nNÚMERO DE PAÍSES:")
print(df["Country"].nunique())

print("\nFATURAS DE CANCELAMENTO:")
print(df["InvoiceNo"].astype(str).str.startswith("C").sum())

print("\nQUANTIDADES NEGATIVAS:")
print((df["Quantity"] < 0).sum())

print("\nPREÇOS ZERO OU NEGATIVOS:")
print((df["UnitPrice"] <= 0).sum())

# Identificar todas as linhas duplicadas
duplicates = df[df.duplicated(keep=False)]

# Agrupar linhas iguais e contar ocorrências
duplicate_groups = (
    duplicates
    .groupby(list(df.columns), dropna=False)
    .size()
    .reset_index(name="Occurrences")
)

print("\nNúmero de grupos duplicados:")
print(len(duplicate_groups))

print("\nNúmero total de ocorrências em grupos duplicados:")
print(duplicate_groups["Occurrences"].sum())

print("\nDistribuição das ocorrências:")
print(duplicate_groups["Occurrences"].value_counts().sort_index())

print("\nExemplos de grupos duplicados:")
print(duplicate_groups.head(10).to_string(index=False))

# Número de clientes por fatura
customers_per_invoice = (
    df.groupby("InvoiceNo")["CustomerID"]
    .nunique()
)

print("\nFaturas associadas a mais de um cliente:")
print((customers_per_invoice > 1).sum())

print("\nFaturas sem cliente identificado:")
print(df[df["CustomerID"].isna()]["InvoiceNo"].nunique())

# Número de produtos por fatura
products_per_invoice = df.groupby("InvoiceNo")["StockCode"].nunique()

print("\nMédia de produtos diferentes por fatura:")
print(products_per_invoice.mean())

print("\nMáximo de produtos diferentes numa fatura:")
print(products_per_invoice.max())

# Países associados a cada cliente
countries_per_customer = df.groupby("CustomerID")["Country"].nunique()

print("\nClientes associados a mais de um país:")
print((countries_per_customer > 1).sum())