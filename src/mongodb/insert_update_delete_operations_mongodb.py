from datetime import datetime
from decimal import Decimal
import pymongo
from bson.decimal128 import Decimal128

# replicaSet is needed for multi-document transactions (same URI as transactions_mongodb.py)
client = pymongo.MongoClient("mongodb://localhost:27017/?replicaSet=rs0")
db = client["online_retail"]


def in_transaction(operation):
    """Runs operation(session) inside a transaction, like START TRANSACTION ... COMMIT in MySQL.
    If anything fails, all the writes of the operation are undone (abort = ROLLBACK)."""
    with client.start_session() as session:
        return session.with_transaction(operation)


def to_dec(val):
    """Converts Decimal/float/str to Decimal128 with 2 decimal places"""
    return Decimal128(f"{Decimal(str(val)):.2f}")


def next_int_id(collection, session=None):
    """Simulates AUTO_INCREMENT in MongoDB (max _id + 1)."""
    doc = collection.find_one(sort=[("_id", -1)], projection={"_id": 1}, session=session)
    return (doc["_id"] + 1) if doc else 1


# ======================================================================
# 1. INSERT - Create a new order (orders, order_lines, invoices)
# ======================================================================
def op_insert_1():
    print("\n--- INSERT: Create a new order ---")
    user_id = 17419
    country_id = 2
    order_date = datetime(2026, 11, 20, 8, 32, 0)
    canceled = False
    items_to_buy = [
        ("10135", 2),
        ("21661", 4),
        ("23152", 6),
    ]

    def operation(session):
        return insert_order(session, user_id, country_id, order_date, canceled, items_to_buy)

    in_transaction(operation)


def insert_order(session, user_id, country_id, order_date, canceled, items_to_buy):
    new_order_id = next_int_id(db["orders"], session)
    next_line_id = next_int_id(db["order_lines"], session)
    new_invoice_no = f"INV_{new_order_id}"

    order_lines_docs = []
    total_items = 0
    total_amount = Decimal("0.00")

    for stock_code, qty in items_to_buy:
        prod = db["products"].find_one({"_id": stock_code}, session=session)
        if not prod:
            raise ValueError(f"Product {stock_code} not found!")

        price = prod["current_price"].to_decimal()
        total_items += qty
        total_amount += price * qty

        order_lines_docs.append({
            "_id": next_line_id,
            "order_id": new_order_id,
            "stock_code": stock_code,
            "quantity": qty,
            "unit_price": to_dec(price),
        })
        next_line_id += 1

    order_doc = {
        "_id": new_order_id,
        "user_id": user_id,
        "country_id": country_id,
        "order_date": order_date,
        "canceled": canceled,
        "total_amount": to_dec(total_amount),
        "total_items": total_items,
    }

    invoice_doc = {
        "_id": new_invoice_no,
        "order_id": new_order_id,
        "invoice_date": order_date,
        "total_amount": to_dec(total_amount),
    }

    # the 3 writes are in the same transaction: all or nothing
    db["orders"].insert_one(order_doc, session=session)
    db["order_lines"].insert_many(order_lines_docs, session=session)
    db["invoices"].insert_one(invoice_doc, session=session)

    print(f"Created Order _id={new_order_id} | total_items={total_items} | total_amount={total_amount:.2f}")
    print(f"Created Invoice _id={new_invoice_no} and {len(order_lines_docs)} order_lines.")

# ======================================================================
# 2. INSERT 2 - Create a failed new order (insufficient stock)
# ======================================================================
def op_insert_2():
    print("\n--- INSERT 2: Create a failed new order ---")
    user_id = 17430
    country_id = 30
    order_date = datetime(2026, 11, 24, 9, 5, 0)
    canceled = False
    stock_code = "20772"
    qty = 1200

    prod = db["products"].find_one({"_id": stock_code})
    if not prod:
        print(f"FAILED: Product {stock_code} not found. Order was NOT created.")
        return

    if prod["stock"] < qty:
        print(
            f"FAILED: Insufficient stock for product {stock_code} "
            f"(requested: {qty}, available: {prod['stock']}). Order was NOT created."
        )
        return

    new_order_id = next_int_id(db["orders"])
    next_line_id = next_int_id(db["order_lines"])
    new_invoice_no = f"INV_{new_order_id}"

    price = prod["current_price"].to_decimal()
    total_amount = price * qty

    db["orders"].insert_one({
        "_id": new_order_id,
        "user_id": user_id,
        "country_id": country_id,
        "order_date": order_date,
        "canceled": canceled,
        "total_amount": to_dec(total_amount),
        "total_items": qty,
    })
    db["order_lines"].insert_one({
        "_id": next_line_id,
        "order_id": new_order_id,
        "stock_code": stock_code,
        "quantity": qty,
        "unit_price": to_dec(price),
    })
    db["invoices"].insert_one({
        "_id": new_invoice_no,
        "order_id": new_order_id,
        "invoice_date": order_date,
        "total_amount": to_dec(total_amount),
    })

    print(f"Created Order _id={new_order_id} | total_items={qty} | total_amount={total_amount:.2f}")

# ======================================================================
# 3. UPDATE 1 - Change quantity of a product in an order
#    Order ID: 592 / Stock Code: 22969 / new quantity: 16
# ======================================================================
def op_update_1():
    print("\n--- UPDATE 1: Change product quantity in Order 592 ---")
    order_id = 592
    stock_code = "22969"
    new_qty = 16

    before_line = db["order_lines"].find_one({"order_id": order_id, "stock_code": stock_code})
    before_order = db["orders"].find_one({"_id": order_id})
    print(f"Before -> line qty: {before_line['quantity']} | order total_items: {before_order['total_items']} | total_amount: {before_order['total_amount']}")

    def operation(session):
        # Update the line
        db["order_lines"].update_one(
            {"order_id": order_id, "stock_code": stock_code},
            {"$set": {"quantity": new_qty}},
            session=session,
        )

        # Recalculate total_items and total_amount from all lines in the order
        totals = list(db["order_lines"].aggregate([
            {"$match": {"order_id": order_id}},
            {"$group": {
                "_id": None,
                "total_items": {"$sum": "$quantity"},
                "total_amount": {"$sum": {"$multiply": ["$quantity", "$unit_price"]}}
            }}
        ], session=session))[0]

        new_total_items = int(totals["total_items"])
        new_total_amount = to_dec(totals["total_amount"].to_decimal())

        db["orders"].update_one(
            {"_id": order_id},
            {"$set": {"total_items": new_total_items, "total_amount": new_total_amount}},
            session=session,
        )
        db["invoices"].update_one(
            {"order_id": order_id},
            {"$set": {"total_amount": new_total_amount}},
            session=session,
        )
        return new_total_items, new_total_amount

    new_total_items, new_total_amount = in_transaction(operation)

    print(f"After  -> line qty: {new_qty} | order total_items: {new_total_items} | total_amount: {new_total_amount}")


# ======================================================================
# 4. UPDATE 2 - Cancel an order (Order ID: 131)
# ======================================================================
def op_update_2():
    print("\n--- UPDATE 2: Cancel Order 131 ---")
    order_id = 131

    order = db["orders"].find_one({"_id": order_id})
    print(f"Before -> canceled: {order['canceled']} | total_items: {order['total_items']} | total_amount: {order['total_amount']}")

    if order["canceled"]:
        print("Order is already canceled.")
        return

    neg_items = -abs(order["total_items"])
    neg_amount = to_dec(-abs(order["total_amount"].to_decimal()))

    def operation(session):
        # 1) Update the order
        db["orders"].update_one(
            {"_id": order_id},
            {"$set": {"canceled": True, "total_items": neg_items, "total_amount": neg_amount}},
            session=session,
        )

        # 2) Make the quantities in order_lines negative
        db["order_lines"].update_many(
            {"order_id": order_id},
            [{"$set": {"quantity": {"$multiply": [{"$abs": "$quantity"}, -1]}}}],
            session=session,
        )

        # 3) Make the total_amount in invoices negative
        db["invoices"].update_one(
            {"order_id": order_id},
            {"$set": {"total_amount": neg_amount}},
            session=session,
        )

    in_transaction(operation)

    after_order = db["orders"].find_one({"_id": order_id})
    print(f"After  -> canceled: {after_order['canceled']} | total_items: {after_order['total_items']} | total_amount: {after_order['total_amount']}")


# ======================================================================
# 5. UPDATE 3 - Change the location of a user
#    User ID: 12517 / new Location ID: 118
# ======================================================================
def op_update_3():
    print("\n--- UPDATE 3: Change location of User 12517 ---")
    user_id = 12517
    new_location_id = 118

    before = db["users"].find_one({"_id": user_id})
    print(f"Before -> user_id: {user_id} | location_id: {before['location_id']}")

    db["users"].update_one(
        {"_id": user_id},
        {"$set": {"location_id": new_location_id}}
    )

    after = db["users"].find_one({"_id": user_id})
    print(f"After  -> user_id: {user_id} | location_id: {after['location_id']}")


# ======================================================================
# 6. DELETE - Delete an order and associated data (Order ID: 5644)
# ======================================================================
def op_delete_order():
    print("\n--- DELETE: Delete Order 5644 and associated data ---")
    order_id = 5644

    def operation(session):
        res_lines = db["order_lines"].delete_many({"order_id": order_id}, session=session)
        res_inv = db["invoices"].delete_one({"order_id": order_id}, session=session)
        res_ord = db["orders"].delete_one({"_id": order_id}, session=session)
        return res_lines, res_inv, res_ord

    res_lines, res_inv, res_ord = in_transaction(operation)

    print(f"Deleted -> order_lines: {res_lines.deleted_count} | invoices: {res_inv.deleted_count} | orders: {res_ord.deleted_count}")


if __name__ == "__main__":
    op_insert_1()
    op_insert_2()
    op_update_1()
    op_update_2()
    op_update_3()
    op_delete_order()
    client.close()