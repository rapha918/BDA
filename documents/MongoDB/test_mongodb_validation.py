import pymongo
from pymongo.errors import WriteError, DuplicateKeyError
from bson.decimal128 import Decimal128
from datetime import datetime

client = pymongo.MongoClient("mongodb://localhost:27017/")
db = client["online_retail"]

passed = 0
failed = 0


# auxiliar function: inserts a document and checks if the result is the expected one
def try_insert(collection_name, document, should_be_accepted, test_name):
    global passed, failed
    try:
        db[collection_name].insert_one(document)
        accepted = True
    except (WriteError, DuplicateKeyError):
        accepted = False

    if accepted == should_be_accepted:
        passed += 1
        result = "OK  "
    else:
        failed += 1
        result = "FAIL"
    status = "accepted" if accepted else "rejected"
    print(f"[{result}] {collection_name}: {test_name} -> {status}")


date = datetime(2011, 12, 9, 12, 50)

C, L, U, P, O, I = -1, -1, -1, "TEST_P", "TEST_O", "TEST_I"


# ----------------------------------------------------------------------
# Valid documents (must be accepted)
# ----------------------------------------------------------------------
print("Valid documents:")
try_insert("countries", {"_id": C, "name": "Test Country"}, True, "valid country")
try_insert("locations", {"_id": L, "city": "Test City", "latitude": 38.72,
                         "longitude": -9.14, "country_id": C}, True, "valid location")
try_insert("customers", {"_id": U, "name": "Test Customer", "location_id": L}, True, "valid customer")
try_insert("products", {"_id": P, "description": "TEST PRODUCT", "stock": 10}, True, "valid product")
try_insert("orders", {"_id": O, "customer_id": U, "country_id": C, "order_date": date,
                      "canceled": False, "total_amount": Decimal128("5.10"),
                      "total_items": 2}, True, "valid order")
try_insert("order_lines", {"_id": -1, "order_id": O, "stock_code": P, "quantity": 2,
                           "unit_price": Decimal128("2.55")}, True, "valid line")
try_insert("order_lines", {"_id": -2, "order_id": O, "stock_code": P, "quantity": -2,
                           "unit_price": Decimal128("2.55")}, True, "return (negative quantity)")
try_insert("invoices", {"_id": I, "order_id": O, "invoice_date": date,
                        "total_amount": Decimal128("5.10")}, True, "valid invoice")


# ----------------------------------------------------------------------
# Invalid documents (must be rejected)
# ----------------------------------------------------------------------
print("\nInvalid documents:")
try_insert("countries", {"_id": -2}, False, "missing name (NOT NULL)")
try_insert("countries", {"_id": -3, "name": "Test Country"}, False, "duplicated name (UNIQUE)")
try_insert("countries", {"_id": C, "name": "Other"}, False, "duplicated _id (PK)")
try_insert("countries", {"_id": "1", "name": "Other 2"}, False, "_id as text instead of int")

try_insert("locations", {"_id": -2, "city": "X", "latitude": 95.0, "longitude": 0.0,
                         "country_id": C}, False, "latitude > 90")
try_insert("locations", {"_id": -3, "city": "X", "latitude": "38.7", "longitude": 0.0,
                         "country_id": C}, False, "latitude as text")

try_insert("customers", {"_id": -2, "name": "", "location_id": L}, False, "empty name")
try_insert("customers", {"_id": -3, "name": "X"}, False, "missing location_id")

try_insert("products", {"_id": "TEST_P2", "description": "X", "stock": -1}, False,
           "negative stock (CHECK)")
try_insert("products", {"_id": "TEST_P3", "description": "X", "stock": 5, "price": 1}, False,
           "extra field (column that does not exist)")

try_insert("orders", {"_id": "TEST_O2", "customer_id": U, "country_id": C, "order_date": "2011-12-09",
                      "canceled": False, "total_amount": Decimal128("1"), "total_items": 1},
           False, "date as text")
try_insert("orders", {"_id": "TEST_O3", "customer_id": U, "country_id": C, "order_date": date,
                      "canceled": "no", "total_amount": Decimal128("1"), "total_items": 1},
           False, "canceled not boolean")

try_insert("order_lines", {"_id": -3, "order_id": O, "stock_code": P, "quantity": 0,
                           "unit_price": Decimal128("1")}, False, "quantity = 0 (CHECK)")
try_insert("order_lines", {"_id": -4, "order_id": O, "stock_code": P, "quantity": 1,
                           "unit_price": Decimal128("0")}, False, "unit_price = 0 (CHECK)")
try_insert("order_lines", {"_id": -5, "order_id": O, "stock_code": P, "quantity": 1,
                           "unit_price": 2.55}, False, "unit_price as double, not decimal")

try_insert("invoices", {"_id": "TEST_I2", "order_id": O, "invoice_date": date,
                        "total_amount": Decimal128("1")}, False,
           "second invoice for the same order (1:1)")


# ----------------------------------------------------------------------
# References are NOT checked by MongoDB (there are no foreign keys).
# In MySQL the same insert fails because of the FOREIGN KEY.
# ----------------------------------------------------------------------
print("\nReferences (MongoDB has no foreign keys):")
try_insert("order_lines", {"_id": -6, "order_id": "000000", "stock_code": P,
                           "quantity": 1, "unit_price": Decimal128("1")}, True,
           "line of an order that does not exist")


# ----------------------------------------------------------------------
# Delete the test documents
# ----------------------------------------------------------------------
db["countries"].delete_many({"_id": {"$in": [-1, -2, -3, "1"]}})
db["locations"].delete_many({"_id": {"$in": [-1, -2, -3]}})
db["customers"].delete_many({"_id": {"$in": [-1, -2, -3]}})
db["products"].delete_many({"_id": {"$in": ["TEST_P", "TEST_P2", "TEST_P3"]}})
db["orders"].delete_many({"_id": {"$in": ["TEST_O", "TEST_O2", "TEST_O3"]}})
db["order_lines"].delete_many({"_id": {"$in": [-1, -2, -3, -4, -5, -6]}})
db["invoices"].delete_many({"_id": {"$in": ["TEST_I", "TEST_I2"]}})

print(f"\nTests passed: {passed} | failed: {failed}")