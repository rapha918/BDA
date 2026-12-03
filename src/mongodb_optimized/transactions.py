
from datetime import datetime
from decimal import Decimal, ROUND_HALF_UP

import json
import time
from pathlib import Path

import pymongo
from bson.decimal128 import Decimal128


client = pymongo.MongoClient(
    "mongodb://localhost:27017/?replicaSet=rs0"
)

db = client["online_retail_optimized"]

users = db["users"]
countries = db["countries"]
products = db["products"]
orders = db["orders"]


# --------------------------------------------------
# Helpers
# --------------------------------------------------

def next_order_id(session):
    last_order = orders.find_one(
        {},
        sort=[("_id", pymongo.DESCENDING)],
        session=session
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
# Create order inside a transaction
# --------------------------------------------------

def create_order(user_id, country_id, order_date, product_list, session):
    user = users.find_one(
        {"_id": user_id},
        session=session
    )

    country = countries.find_one(
        {"_id": country_id},
        session=session
    )

    if user is None:
        raise ValueError(f"User {user_id} does not exist.")

    if country is None:
        raise ValueError(f"Country {country_id} does not exist.")

    # Combine repeated products.
    quantities = {}

    for stock_code, quantity in product_list:
        if quantity <= 0:
            raise ValueError("Quantities must be positive.")

        quantities[stock_code] = (
            quantities.get(stock_code, 0) + quantity
        )

    items = []

    # Check and decrease stock product by product.
    for stock_code, quantity in quantities.items():
        product = products.find_one(
            {"_id": stock_code},
            session=session
        )

        if product is None:
            raise ValueError(
                f"Product {stock_code} does not exist."
            )

        result = products.update_one(
            {
                "_id": stock_code,
                "stock": {"$gte": quantity}
            },
            {
                "$inc": {"stock": -quantity}
            },
            session=session
        )

        if result.modified_count != 1:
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

    # Create the order after all stock updates succeed.
    order_id = next_order_id(session)

    total_items, total_amount = calculate_totals(items)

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

    orders.insert_one(order, session=session)

    return order_id




def get_database_snapshot():
    order_count = orders.count_documents({})

    item_result = list(orders.aggregate([
        {"$unwind": "$items"},
        {"$count": "total"}
    ]))

    invoice_count = orders.count_documents({
        "invoice": {"$exists": True}
    })

    stock_result = list(products.aggregate([
        {"$group": {"_id": None, "total": {"$sum": "$stock"}}}
    ]))

    return {
        "orders": order_count,
        "item_lines": item_result[0]["total"] if item_result else 0,
        "invoices": invoice_count,
        "total_stock": stock_result[0]["total"] if stock_result else 0
    }


transaction_results = {}


# --------------------------------------------------
# Cleanup helper (keeps DB clean after Scenario 1)
# --------------------------------------------------

def cleanup_order(order_id, product_list):
    if order_id is None:
        return
    orders.delete_one({"_id": order_id})
    for stock_code, quantity in product_list:
        products.update_one({"_id": stock_code}, {"$inc": {"stock": quantity}})
    print(f"[Cleanup] Removed test order {order_id} and restored product stock.")


# --------------------------------------------------
# Run a transaction
# --------------------------------------------------

def run_transaction(description, user_id, country_id, order_date, product_list, expected="success"):
    before = get_database_snapshot()
    start = time.perf_counter()

    order_id = None
    error_message = None
    actual = "success"

    try:
        with client.start_session() as session:
            with session.start_transaction():
                order_id = create_order(
                    user_id=user_id,
                    country_id=country_id,
                    order_date=order_date,
                    product_list=product_list,
                    session=session
                )

        print(f"{description}: SUCCESS")
        print(f"Order created: {order_id}")

    except (ValueError, pymongo.errors.PyMongoError) as error:
        actual = "failure"
        error_message = str(error)

        print(f"{description}: ROLLBACK")
        print(f"Reason: {error}")

    seconds = round(time.perf_counter() - start, 4)
    after = get_database_snapshot()

    transaction_results[description] = {
        "expected": expected,
        "ok": actual == expected,
        "verdict": (
            "PASSED - transaction committed"
            if actual == "success" and expected == "success"
            else "PASSED - transaction rolled back"
            if actual == "failure" and expected == "failure" and before == after
            else "FAILED"
        ),
        "error": error_message,
        "order_id": order_id,
        "before": before,
        "after": after,
        "seconds": seconds
    }

    return order_id


# --------------------------------------------------
# Scenario 1 - Successful transaction (with cleanup)
# --------------------------------------------------

def scenario_1():
    items = [
        ("10135", 2),
        ("21661", 4),
        ("23152", 6)
    ]
    order_id = run_transaction(
        "SCENARIO 1 - Valid order",
        user_id=17419,
        country_id=2,
        order_date=datetime(2026, 11, 20, 8, 32),
        product_list=items,
        expected="success"
    )
    cleanup_order(order_id, items)


# --------------------------------------------------
# Scenario 2 - Insufficient stock (User 17430, Country 30)
# --------------------------------------------------

def scenario_2():
    run_transaction(
        "SCENARIO 2 - Insufficient stock",
        user_id=17430,
        country_id=30,
        order_date=datetime(2026, 11, 24, 9, 5),
        product_list=[
            ("20772", 1200)
        ],
        expected="failure"
    )


# --------------------------------------------------
# Scenario 3 - Insufficient stock on third product
# --------------------------------------------------

def scenario_3():
    product = products.find_one({"_id": "23152"})

    if product is None:
        print("SCENARIO 3: Product 23152 does not exist.")
        return

    unavailable_quantity = product["stock"] + 1

    run_transaction(
        "SCENARIO 3 - Third product insufficient stock",
        user_id=17419,
        country_id=2,
        order_date=datetime(2026, 11, 20, 8, 32),
        product_list=[
            ("10135", 2),
            ("21661", 4),
            ("23152", unavailable_quantity)
        ],
        expected="failure"
    )


# --------------------------------------------------
# Scenario 4 - Non-existent third product
# --------------------------------------------------

def scenario_4():
    run_transaction(
        "SCENARIO 4 - Non-existent product",
        user_id=17419,
        country_id=2,
        order_date=datetime(2026, 11, 20, 8, 32),
        product_list=[
            ("10135", 2),
            ("21661", 4),
            ("NO-SUCH-PRODUCT", 6)
        ],
        expected="failure"
    )


# --------------------------------------------------
# Main
# --------------------------------------------------

def main():
    try:
        scenario_1()
        print()

        scenario_2()
        print()

        scenario_3()
        print()

        scenario_4()

    finally:
        output_dir = Path("results")
        output_dir.mkdir(exist_ok=True)

        with open(
            output_dir / "mongodb_optimized_transaction_results.json",
            "w",
            encoding="utf-8"
        ) as file:
            json.dump(
                transaction_results,
                file,
                indent=4,
                ensure_ascii=False
            )

        client.close()


if __name__ == "__main__":
    main()