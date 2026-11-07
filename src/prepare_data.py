import pandas as pd

# Ler o dataset original CSV
df = pd.read_csv("data/Online Retail.csv")

print("Registos originais:", len(df))

# Selecionar uma amostra de 100 000 registos
sample = df.sample(
    n=100000,
    random_state=42
)

# Guardar a amostra
sample.to_csv(
    "data/processed/online_retail_100k.csv",
    index=False
)

print("Amostra criada com sucesso!")
print("Número de registos:", len(sample))