from datetime import datetime
from decimal import Decimal
import pymongo
from bson.decimal128 import Decimal128
from pymongo.errors import PyMongoError

client = pymongo.MongoClient("mongodb://localhost:27017/")
db = client["online_retail"]


def to_dec(val):
    return Decimal128(f"{Decimal(str(val)):.2f}")


def next_int_id(collection, session=None):
    doc = collection.find_one(sort=[("_id", -1)], projection={"_id": 1}, session=session)
    return (doc["_id"] + 1) if doc else 1


def snapshot():
    """Counts documents and total stock (equivalent to MySQL SNAPSHOT_SQL)."""
    stock_agg = list(db["products"].aggregate([
        {"$group": {"_id": None, "total_stock": {"$sum": "$stock"}}}
    ]))
    return {
        "orders": db["orders"].count_documents({}),
        "order_lines": db["order_lines"].count_documents({}),
        "invoices": db["invoices"].count_documents({}),
        "total_stock": stock_agg[0]["total_stock"] if stock_agg else 0,
    }


def run_order_transaction(title, user_id, country_id, order_date, items, expect_success=True):
    print(f"\n{'=' * 65}")
    print(f"{title}  [expected: {'SUCCESS' if expect_success else 'FAILURE + ROLLBACK'}]")
    print(f"{'=' * 65}")

    before = snapshot()
    print(f"BEFORE : {before}")

    created_order_id = None

    with client.start_session() as session:
        session.start_transaction()
        try:
            new_order_id = next_int_id(db["orders"], session=session)
            next_line_id = next_int_id(db["order_lines"], session=session)
            new_invoice_no = f"INV_{new_order_id}"

            # 1) Insert initial order (totals = 0, updated after lines)
            db["orders"].insert_one({
                "_id": new_order_id,
                "user_id": user_id,
                "country_id": country_id,
                "order_date": order_date,
                "canceled": False,
                "total_amount": to_dec(0),
                "total_items": 0,
            }, session=session)

            total_items = 0
            total_amount = Decimal("0.00")

            # 2) For each item: insert order_line and decrement product stock
            for stock_code, qty in items:
                prod = db["products"].find_one({"_id": stock_code}, session=session)
                if not prod:
                    raise ValueError(f"Product '{stock_code}' does not exist!")

                price = prod["current_price"].to_decimal()
                total_items += qty
                total_amount += price * qty

                db["order_lines"].insert_one({
                    "_id": next_line_id,
                    "order_id": new_order_id,
                    "stock_code": stock_code,
                    "quantity": qty,
                    "unit_price": to_dec(price),
                }, session=session)
                next_line_id += 1

                # Decrement stock -> fails $jsonSchema (minimum: 0) if stock becomes negative
                db["products"].update_one(
                    {"_id": stock_code},
                    {"$inc": {"stock": -qty}},
                    session=session,
                )

            # 3) Update order totals
            db["orders"].update_one(
                {"_id": new_order_id},
                {"$set": {
                    "total_amount": to_dec(total_amount),
                    "total_items": total_items,
                }},
                session=session,
            )

            # 4) Insert invoice
            db["invoices"].insert_one({
                "_id": new_invoice_no,
                "order_id": new_order_id,
                "invoice_date": order_date,
                "total_amount": to_dec(total_amount),
            }, session=session)

            # 5) Commit transaction
            session.commit_transaction()
            created_order_id = new_order_id
            print(f"COMMIT : Order {new_order_id} created | items={total_items} | amount={total_amount:.2f}")

        except (PyMongoError, ValueError) as e:
            print(f"ERROR  : {e}")
            if session.in_transaction:
                session.abort_transaction()
            print("ROLLBACK: Transaction aborted (all partial changes undone).")

    after = snapshot()
    print(f"AFTER  : {after}")

    if expect_success:
        ok = (after["orders"] == before["orders"] + 1)
        print(f"RESULT : {'PASSED (committed)' if ok else 'FAILED'}")
    else:
        ok = (after == before)
        print(f"RESULT : {'PASSED (database identical to before)' if ok else 'FAILED (data changed!)'}")

    return created_order_id


def cleanup_order(order_id, items):
    """Removes the test order from Scenario 1 and restores stock so the DB stays clean."""
    if order_id is None:
        return
    db["order_lines"].delete_many({"order_id": order_id})
    db["invoices"].delete_one({"order_id": order_id})
    db["orders"].delete_one({"_id": order_id})
    for stock_code, qty in items:
        db["products"].update_one({"_id": stock_code}, {"$inc": {"stock": qty}})
    print(f"\n[Cleanup] Removed test order {order_id} and restored product stock.")


def main():
    # Scenario 1: SUCCESS - place an order with 3 products and reduce stock
    items_s1 = [("10135", 2), ("21661", 4), ("23152", 6)]
    created_id = run_order_transaction(
        title="SCENARIO 1 - INSERT 1 (SUCCESS)",
        user_id=17419,
        country_id=2,
        order_date=datetime(2026, 11, 20, 8, 32, 0),
        items=items_s1,
        expect_success=True,
    )

    # Restore DB before running failure scenarios (optional, keeps DB clean)
    cleanup_order(created_id, items_s1)

    # Scenario 2: FAILURE - not enough stock (20772 has 1197, ordering 1200)
    run_order_transaction(
        title="SCENARIO 2 - INSERT 2 (FAILURE: insufficient stock)",
        user_id=17430,
        country_id=30,
        order_date=datetime(2026, 11, 24, 9, 5, 0),
        items=[("20772", 1200)],
        expect_success=False,
    )

    # Scenario 3: FAILURE - 3rd product exceeds available stock (stock + 1)
    stock_23152 = db["products"].find_one({"_id": "23152"})["stock"]
    run_order_transaction(
        title="SCENARIO 3 - EXTRA (FAILURE: 3rd product out of stock)",
        user_id=17419,
        country_id=2,
        order_date=datetime(2026, 11, 20, 8, 32, 0),
        items=[("10135", 2), ("21661", 4), ("23152", stock_23152 + 1)],
        expect_success=False,
    )

    # Scenario 4: FAILURE - 3rd product does not exist
    run_order_transaction(
        title="SCENARIO 4 - EXTRA (FAILURE: non-existent product)",
        user_id=17419,
        country_id=2,
        order_date=datetime(2026, 11, 20, 8, 32, 0),
        items=[("10135", 2), ("21661", 4), ("NO-SUCH-PRODUCT", 6)],
        expect_success=False,
    )

    client.close()


if __name__ == "__main__":
    main()