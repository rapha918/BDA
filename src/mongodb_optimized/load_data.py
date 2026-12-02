import csv
import json
import time
from pathlib import Path
from datetime import datetime

from pymongo import MongoClient
from bson.decimal128 import Decimal128


# Configuration
MONGO_URI = "mongodb://localhost:27017/"
DB_NAME = "online_retail_optimized"

DATA_DIR = Path("data/processed")
RESULTS_DIR = Path("results")
RESULTS_FILE = RESULTS_DIR / "mongodb_optimized_load_insert_many.json"

BATCH_SIZE = 5000

def read_csv(filename):
    path = DATA_DIR / filename

    with open(path, "r", encoding="utf-8-sig", newline="") as file:
        return list(csv.DictReader(file))


def to_int(value):
    return int(value)


def to_decimal(value):
    return Decimal128(str(value))


def to_datetime(value):
    return datetime.fromisoformat(value)


def decimal_to_string(value):
    if isinstance(value, Decimal128):
        return str(value.to_decimal())
    return str(value)


def insert_documents(collection, documents):
    collection.delete_many({})

    if not documents:
        return 0

    for start in range(0, len(documents), BATCH_SIZE):
        batch = documents[start:start + BATCH_SIZE]
        collection.insert_many(batch)

    return collection.count_documents({})


def main():
    start_total = time.perf_counter()

    client = MongoClient(MONGO_URI)
    db = client[DB_NAME]

    print("Reading CSV files...")

    countries_rows = read_csv("countries.csv")
    locations_rows = read_csv("locations.csv")
    users_rows = read_csv("users.csv")
    products_rows = read_csv("products.csv")
    orders_rows = read_csv("orders.csv")
    invoices_rows = read_csv("invoices.csv")
    order_lines_rows = read_csv("order_lines.csv")

    # Lookup dictionaries
    countries_by_id = {
        to_int(row["country_id"]): row["name"]
        for row in countries_rows
    }

    users_by_id = {
        to_int(row["user_id"]): row
        for row in users_rows
    }

    products_by_code = {
        row["stock_code"]: row
        for row in products_rows
    }

    invoices_by_order = {
        to_int(row["order_id"]): row
        for row in invoices_rows
    }

    lines_by_order = {}

    for row in order_lines_rows:
        order_id = to_int(row["order_id"])
        lines_by_order.setdefault(order_id, []).append(row)

    # Build independent collections
    users = [
        {
            "_id": to_int(row["user_id"]),
            "name": row["name"],
            "location_id": to_int(row["location_id"])
        }
        for row in users_rows
    ]

    locations = []

    for row in locations_rows:
        latitude = row["latitude"]
        longitude = row["longitude"]

        locations.append({
            "_id": to_int(row["location_id"]),
            "country_id": to_int(row["country_id"]),
            "city": row["city"],
            "latitude": float(latitude) if latitude else None,
            "longitude": float(longitude) if longitude else None
        })

    countries = [
        {
            "_id": to_int(row["country_id"]),
            "name": row["name"]
        }
        for row in countries_rows
    ]

    products = [
        {
            "_id": row["stock_code"],
            "description": row["description"],
            "current_price": to_decimal(row["current_price"]),
            "stock": to_int(row["stock"])
        }
        for row in products_rows
    ]

    # Build optimised order documents
    orders = []

    for row in orders_rows:
        order_id = to_int(row["order_id"])
        user_id = to_int(row["user_id"])
        country_id = to_int(row["country_id"])

        if user_id not in users_by_id:
            raise ValueError(f"User {user_id} not found for order {order_id}")

        if country_id not in countries_by_id:
            raise ValueError(f"Country {country_id} not found for order {order_id}")

        if order_id not in invoices_by_order:
            raise ValueError(f"Invoice not found for order {order_id}")

        if order_id not in lines_by_order:
            raise ValueError(f"No order lines found for order {order_id}")

        user = users_by_id[user_id]
        invoice = invoices_by_order[order_id]

        items = []

        for line in lines_by_order[order_id]:
            stock_code = line["stock_code"]

            if stock_code not in products_by_code:
                raise ValueError(
                    f"Product {stock_code} not found for order {order_id}"
                )

            product = products_by_code[stock_code]

            items.append({
                "stock_code": stock_code,
                "description": product["description"],
                "quantity": to_int(line["quantity"]),
                "unit_price": to_decimal(line["unit_price"])
            })

        orders.append({
            "_id": order_id,
            "order_date": to_datetime(row["order_date"]),
            "canceled": bool(to_int(row["canceled"])),
            "country": countries_by_id[country_id],
            "user": {
                "user_id": user_id,
                "name": user["name"],
                "location_id": to_int(user["location_id"])
            },
            "items": items,
            "invoice": {
                "code": str(invoice["invoice_no"]),
                "created_at": to_datetime(invoice["invoice_date"])
            },
            "total_items": to_int(row["total_items"]),
            "total_amount": to_decimal(row["total_amount"])
        })

    print("Inserting documents...")

    collections = {
        "users": users,
        "locations": locations,
        "countries": countries,
        "products": products,
        "orders": orders
    }

    load_times = {}
    counts = {}

    for name, documents in collections.items():
        start = time.perf_counter()

        count = insert_documents(db[name], documents)

        elapsed = time.perf_counter() - start

        load_times[name] = round(elapsed, 4)
        counts[name] = count

        print(f"{name}: {count} documents ({elapsed:.2f}s)")

    # Verify embedded order lines and calculate fingerprint
    line_stats = list(db.orders.aggregate([
        {"$unwind": "$items"},
        {
            "$group": {
                "_id": None,
                "line_count": {"$sum": 1},
                "sum_quantity": {"$sum": "$items.quantity"},
                "sum_line_amount": {
                    "$sum": {
                        "$multiply": [
                            "$items.quantity",
                            "$items.unit_price"
                        ]
                    }
                }
            }
        }
    ]))

    order_stats = list(db.orders.aggregate([
        {
            "$group": {
                "_id": None,
                "sum_order_total_amount": {"$sum": "$total_amount"},
                "canceled_orders": {
                    "$sum": {"$cond": ["$canceled", 1, 0]}
                },
                "min_order_date": {"$min": "$order_date"},
                "max_order_date": {"$max": "$order_date"}
            }
        }
    ]))

    line_stats = line_stats[0] if line_stats else {}
    order_stats = order_stats[0] if order_stats else {}

    fingerprint = {
        "line_count": line_stats.get("line_count", 0),
        "sum_quantity": line_stats.get("sum_quantity", 0),
        "sum_line_amount": decimal_to_string(
            line_stats.get("sum_line_amount", Decimal128("0"))
        ),
        "sum_order_total_amount": decimal_to_string(
            order_stats.get("sum_order_total_amount", Decimal128("0"))
        ),
        "canceled_orders": order_stats.get("canceled_orders", 0),
        "distinct_products_sold": len(db.orders.distinct("items.stock_code")),
        "locations_with_users": len(db.users.distinct("location_id")),
        "distinct_active_users": len(
            db.orders.distinct("user.user_id")
        ),
        "min_order_date": (
            order_stats["min_order_date"].isoformat()
            if order_stats.get("min_order_date") else None
        ),
        "max_order_date": (
            order_stats["max_order_date"].isoformat()
            if order_stats.get("max_order_date") else None
        )
    }

    # Basic consistency checks
    checks = {
        "users": counts["users"] == len(users_rows),
        "locations": counts["locations"] == len(locations_rows),
        "countries": counts["countries"] == len(countries_rows),
        "products": counts["products"] == len(products_rows),
        "orders": counts["orders"] == len(orders_rows),
        "order_lines": fingerprint["line_count"] == len(order_lines_rows),
        "invoices": counts["orders"] == len(invoices_rows)
    }

    results = {
        "database": DB_NAME,
        "load_method": "insert_many",
        "batch_size": BATCH_SIZE,
        "load_times_seconds": load_times,
        "total_load_time_seconds": round(
            sum(load_times.values()), 4
        ),
        "counts": counts,
        "fingerprint": fingerprint,
        "checks": checks,
        "all_checks_passed": all(checks.values()),
        "total_execution_time_seconds": round(
            time.perf_counter() - start_total, 4
        )
    }

    RESULTS_DIR.mkdir(parents=True, exist_ok=True)

    with open(RESULTS_FILE, "w", encoding="utf-8") as file:
        json.dump(results, file, indent=4, ensure_ascii=False)

    print("\nFingerprint:")
    print(json.dumps(fingerprint, indent=4, ensure_ascii=False))

    print("\nChecks:")
    for name, passed in checks.items():
        print(f"{name}: {'OK' if passed else 'FAILED'}")

    print(f"\nAll checks passed: {all(checks.values())}")
    print(f"Results saved to: {RESULTS_FILE}")

    client.close()


if __name__ == "__main__":
    main()
