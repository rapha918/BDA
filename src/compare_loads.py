import json
from pathlib import Path
import pandas as pd

def main():
    results_dir = Path("results")
    mysql_file = results_dir / "mysql_load_insert.json"
    mongo_file = results_dir / "mongodb_load_insert_many.json"

    if not mysql_file.exists() or not mongo_file.exists():
        print("Error: Missing JSON files in the results/ folder.")
        return

    # Read the data
    with open(mysql_file) as f:
        mysql_data = json.load(f)
    with open(mongo_file) as f:
        mongo_data = json.load(f)

    # 1. Check Consistency (Fingerprint)
    print("=== CONSISTENCY CHECK ===")
    # Compare only the values that both fingerprints have (MySQL also has sum_current_price).
    # Numbers are compared with a tolerance of 0.005 (rounding of the sums), the rest as text.
    my_fp, mo_fp = mysql_data["fingerprint"], mongo_data["fingerprint"]
    is_consistent = True
    for key in my_fp:
        if key not in mo_fp:
            print(f"  (skipped) {key}: only in MySQL")
            continue
        a, b = my_fp[key], mo_fp[key]
        if isinstance(a, (int, float)) and isinstance(b, (int, float)):
            same = abs(a - b) < 0.005
        else:
            same = str(a) == str(b)
        is_consistent &= same
        print(f"  {'OK  ' if same else 'DIFF'} {key}: mysql={a} mongodb={b}")
    print(f"Are the data mathematically identical in both engines? {'YES' if is_consistent else 'NO'}\n")

    # 2. Compare Data Ingestion Times
    print("=== DATA INGESTION TIMES COMPARISON (Seconds) ===")
    
    mysql_times = mysql_data["load_seconds_per_table"]
    mongo_times = mongo_data["load_seconds_per_table"]
    
    # Create a DataFrame for a clean visualization
    df = pd.DataFrame({
        "Table / Collection": list(mysql_times.keys()),
        "Rows": [mysql_data["row_counts"][k] for k in mysql_times.keys()],
        "MySQL (s)": list(mysql_times.values()),
        "MongoDB (s)": list(mongo_times.values())
    })
    
    # Calculate the difference and determine the winner
    df["Difference (s)"] = (df["MySQL (s)"] - df["MongoDB (s)"]).round(3)
    df["Faster Engine"] = df.apply(lambda row: "MongoDB" if row["MongoDB (s)"] < row["MySQL (s)"] else "MySQL", axis=1)

    # Print the table
    print(df.to_string(index=False))
    
    # Print Totals
    print("-" * 75)
    print(f"TOTAL TIME MySQL:   {mysql_data['load_seconds_total']} seconds")
    print(f"TOTAL TIME MongoDB: {mongo_data['load_seconds_total']} seconds")
    
    winner = "MongoDB" if mongo_data['load_seconds_total'] < mysql_data['load_seconds_total'] else "MySQL"
    print(f"\nOverall Winner: {winner}")

if __name__ == "__main__":
    main()