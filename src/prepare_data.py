import pandas as pd
from pathlib import Path

TARGET = 100_000
SEED = 42

df = pd.read_csv("data/Online Retail.csv")

print("original lines:", len(df))


def apply_filter(data, condition, description):
    before = len(data)
    data = data.loc[condition].copy()
    removed = before - len(data)
    print(f"{description}: {removed} removed lines")
    return data


df["Quantity"] = pd.to_numeric(df["Quantity"], errors="raise")
df["UnitPrice"] = pd.to_numeric(df["UnitPrice"], errors="raise")

df["InvoiceNo"] = df["InvoiceNo"].astype("string").str.strip()
df["Description"] = df["Description"].astype("string").str.strip()

customer_ids = pd.to_numeric(df["CustomerID"], errors="coerce")

df = apply_filter(
    df,
    ~customer_ids.eq(15287),
    "CustomerID 15287"
)

valid_description = (
    df["Description"].notna()
    & df["Description"].ne("")
)

df = apply_filter(
    df,
    valid_description,
    "Empty descriptions"
)

df = apply_filter(
    df,
    df["UnitPrice"] > 0,
    "Prices <= 0"
)

is_return = (
    df["InvoiceNo"].str.upper().str.startswith("C", na=False)
    & (df["Quantity"] < 0)
)

valid_quantity = (
    (df["Quantity"] > 0) | is_return
)

df = apply_filter(
    df,
    valid_quantity,
    "Zero or negative quantity values that are not returns"
)

adjustment_description = df["Description"].str.contains(
    r"\b(?:damaged|check)\b",
    case=False,
    regex=True,
    na=False
)

df = apply_filter(
    df,
    ~adjustment_description,
    "checked / damaged descriptions"
)

before = len(df)
df = df.drop_duplicates().copy()


if df["InvoiceNo"].isna().any() or df["InvoiceNo"].eq("").any():
    raise ValueError("There are lines without InvoiceNo.")


invoice_sizes = df.groupby("InvoiceNo", sort=False).size()

shuffled_sizes = invoice_sizes.sample(
    frac=1,
    random_state=SEED
)

invoice_numbers = shuffled_sizes.index.tolist()
line_counts = shuffled_sizes.to_numpy(dtype=int)


bit_mask = (1 << (TARGET + 1)) - 1
reachable = 1 

previous_sum = [-1] * (TARGET + 1)
previous_invoice = [-1] * (TARGET + 1)

for i, count in enumerate(line_counts):

    if count > TARGET:
        continue

    shifted = (reachable << int(count)) & bit_mask
    new_sums = shifted & ~reachable

    while new_sums:
        bit = new_sums & -new_sums
        total = bit.bit_length() - 1

        previous_sum[total] = total - int(count)
        previous_invoice[total] = i

        new_sums ^= bit

    reachable |= shifted

    if reachable & (1 << TARGET):
        break

if not (reachable & (1 << TARGET)):
    max_reachable = reachable.bit_length() - 1

    raise ValueError(
        f"Not possible to find invoice combinations"
        f"with {TARGET} lines. "
    )

selected_invoices = set()
total = TARGET

while total > 0:
    invoice_index = previous_invoice[total]

    if invoice_index < 0:
        raise RuntimeError("Error selecting invoices")

    selected_invoices.add(invoice_numbers[invoice_index])
    total = previous_sum[total]

sample = df[df["InvoiceNo"].isin(selected_invoices)].copy()

assert len(sample) == TARGET
assert sample["InvoiceNo"].nunique() == len(selected_invoices)
assert sample.duplicated().sum() == 0

selected_sizes = sample.groupby("InvoiceNo").size()

for invoice, size in selected_sizes.items():
    assert size == invoice_sizes[invoice]

output_path = Path("data/processed/online_retail_100k.csv")
output_path.parent.mkdir(parents=True, exist_ok=True)

sample.to_csv(output_path, index=False)


print("final amount of lines:", len(sample))