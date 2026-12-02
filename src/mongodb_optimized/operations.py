
from datetime import datetime
from decimal import Decimal, ROUND_HALF_UP

import json
import time
from pathlib import Path

import pymongo
from bson.decimal128 import Decimal128


client = pymongo.MongoClient("mongodb://localhost:27017/")
db = client["online_retail_optimized"]

users = db["users"]
countries = db["countries"]
products = db["products"]
orders = db["orders"]


# --------------------------------------------------
# Helpers
# --------------------------------------------------

def next_order_id():
    last_order = orders.find_one(
        {},
        sort=[("_id", pymongo.DESCENDING)]
    )
    return 1 if last_order is None else last_order["_id"] + 1


def to_decimal(value):
    if isinstance(value, Decimal128):
        return value.to_decimal()
    return Decimal(str(value))


def calculate_totals(items):
    total_items = sum(item["quantity"] for item in items)

    total_amount = sum(
        (
            to_decimal(item["unit_price"]) * item["quantity"]
            for item in items
        ),
        Decimal("0")
    )

    total_amount = total_amount.quantize(
        Decimal("0.01"),
        rounding=ROUND_HALF_UP
    )

    return total_items, Decimal128(total_amount)


# --------------------------------------------------
# INSERT - Create an order (without changing stock)
# --------------------------------------------------

def create_order(user_id, country_id, order_date, product_list):
    user = users.find_one({"_id": user_id})
    country = countries.find_one({"_id": country_id})

    if user is None:
        raise ValueError(f"User {user_id} does not exist.")

    if country is None:
        raise ValueError(f"Country {country_id} does not exist.")

    quantities = {}

    for stock_code, quantity in product_list:
        if quantity <= 0:
            raise ValueError("Quantities must be positive.")

        quantities[stock_code] = (
            quantities.get(stock_code, 0) + quantity
        )

    items = []

    for stock_code, quantity in quantities.items():
        product = products.find_one({"_id": stock_code})

        if product is None:
            raise ValueError(f"Product {stock_code} does not exist.")

        if product["stock"] < quantity:
            raise ValueError(
                f"Insufficient stock for product {stock_code}. "
                f"Available: {product['stock']}, requested: {quantity}."
            )

        items.append({
            "stock_code": stock_code,
            "description": product["description"],
            "quantity": quantity,
            "unit_price": product["current_price"]
        })

    total_items, total_amount = calculate_totals(items)
    order_id = next_order_id()

    order = {
        "_id": order_id,
        "order_date": order_date,
        "canceled": False,
        "country": country["name"],
        "user": {
            "user_id": user_id,
            "name": user["name"],
            "location_id": user["location_id"]
        },
        "items": items,
        "invoice": {
            "code": str(order_id),
            "created_at": order_date
        },
        "total_items": total_items,
        "total_amount": total_amount
    }

    orders.insert_one(order)
    return order_id


def op_insert_1():
    order_id = create_order(
        17419,
        2,
        datetime(2026, 11, 20, 8, 32),
        [
            ("10135", 2),
            ("21661", 4),
            ("23152", 6)
        ]
    )
    print(f"INSERT 1: Order {order_id} created.")


def op_insert_2():
    try:
        create_order(
            17430,
            30,
            datetime(2026, 11, 24, 9, 5),
            [("20772", 1200)]
        )
        print("INSERT 2: Order created.")
        return "SUCCESS"
    except ValueError as error:
        print(f"INSERT 2: Expected failure - {error}")
        return "EXPECTED FAILURE"

# --------------------------------------------------
# UPDATE 1 - Change product quantity in an order
# --------------------------------------------------

def op_update_quantity():
    result = orders.update_one(
        {
            "_id": 592,
            "items.stock_code": "22969"
        },
        {
            "$set": {"items.$.quantity": 16}
        }
    )

    if result.matched_count == 0:
        raise ValueError("Order or product not found.")

    order = orders.find_one({"_id": 592})
    total_items, total_amount = calculate_totals(order["items"])

    orders.update_one(
        {"_id": 592},
        {
            "$set": {
                "total_items": total_items,
                "total_amount": total_amount
            }
        }
    )

    print("UPDATE 1: Order 592 updated.")


# --------------------------------------------------
# UPDATE 2 - Cancel an order
# --------------------------------------------------

def op_cancel_order():
    order = orders.find_one({"_id": 131})

    if order is None:
        raise ValueError("Order 131 does not exist.")

    negative_items = [
        {**item, "quantity": -abs(item["quantity"])}
        for item in order["items"]
    ]

    total_items, total_amount = calculate_totals(negative_items)

    orders.update_one(
        {"_id": 131},
        {
            "$set": {
                "canceled": True,
                "items": negative_items,
                "total_items": total_items,
                "total_amount": total_amount
            }
        }
    )

    print("UPDATE 2: Order 131 canceled.")


# --------------------------------------------------
# UPDATE 3 - Change user location
# --------------------------------------------------

def op_update_user_location():
    result = users.update_one(
        {"_id": 12517},
        {"$set": {"location_id": 118}}
    )

    if result.matched_count == 0:
        raise ValueError("User 12517 does not exist.")

    print("UPDATE 3: User 12517 location updated.")


# --------------------------------------------------
# DELETE - Delete an order
# --------------------------------------------------

def op_delete_order():
    result = orders.delete_one({"_id": 5644})

    if result.deleted_count == 0:
        raise ValueError("Order 5644 does not exist.")

    print("DELETE: Order 5644 deleted.")




def run_timed_operation(name, operation, results):
    start = time.perf_counter()

    try:
        result = operation()
        status = result if result else "SUCCESS"
        error = None
    except Exception as exception:
        status = "FAILED"
        error = str(exception)
        print(f"{name}: ERROR - {error}")

    seconds = round(time.perf_counter() - start, 4)

    results[name] = {
        "result": status,
        "error": error,
        "seconds": seconds
    }

# --------------------------------------------------
# Main
# --------------------------------------------------

def main():
    results = {}

    operations = [
        ("INSERT - create a new order", op_insert_1),
        ("INSERT - insufficient stock", op_insert_2),
        ("UPDATE quantity", op_update_quantity),
        ("UPDATE location", op_update_user_location),
        ("UPDATE cancel", op_cancel_order),
        ("DELETE", op_delete_order)
    ]

    try:
        for name, operation in operations:
            run_timed_operation(name, operation, results)

    finally:
        output_dir = Path("results")
        output_dir.mkdir(exist_ok=True)

        with open(
            output_dir / "mongodb_optimized_modification_times.json",
            "w",
            encoding="utf-8"
        ) as file:
            json.dump(results, file, indent=4, ensure_ascii=False)

        client.close()


if __name__ == "__main__":
    main()