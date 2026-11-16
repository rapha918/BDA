import pymongo

client = pymongo.MongoClient("mongodb://localhost:27017/")
db = client["online_retail"]


# ----------------------------------------------------------------------
# Validators ($jsonSchema), one per collection
# ----------------------------------------------------------------------

countries_validator = {
    "$jsonSchema": {
        "bsonType": "object",
        "required": ["_id", "name"],
        "additionalProperties": False,
        "properties": {
            "_id": {"bsonType": "int", "description": "country_id (PK)"},
            "name": {"bsonType": "string", "minLength": 1, "maxLength": 50,
                     "description": "country name (UNIQUE)"}
        }
    }
}

locations_validator = {
    "$jsonSchema": {
        "bsonType": "object",
        "required": ["_id", "city", "latitude", "longitude", "country_id"],
        "additionalProperties": False,
        "properties": {
            "_id": {"bsonType": "int", "description": "location_id (PK)"},
            "city": {"bsonType": "string", "minLength": 1, "maxLength": 100},
            "latitude": {"bsonType": "double", "minimum": -90, "maximum": 90},
            "longitude": {"bsonType": "double", "minimum": -180, "maximum": 180},
            "country_id": {"bsonType": "int", "description": "FK -> countries._id"}
        }
    }
}

customers_validator = {
    "$jsonSchema": {
        "bsonType": "object",
        "required": ["_id", "name", "location_id"],
        "additionalProperties": False,
        "properties": {
            "_id": {"bsonType": "int", "description": "customer_id (PK) = CustomerID"},
            "name": {"bsonType": "string", "minLength": 1, "maxLength": 100},
            "location_id": {"bsonType": "int", "description": "FK -> locations._id"}
        }
    }
}

products_validator = {
    "$jsonSchema": {
        "bsonType": "object",
        "required": ["_id", "description", "stock"],
        "additionalProperties": False,
        "properties": {
            "_id": {"bsonType": "string", "minLength": 1, "maxLength": 12,
                    "description": "stock_code (PK)"},
            "description": {"bsonType": "string", "minLength": 1, "maxLength": 255},
            "stock": {"bsonType": "int", "minimum": 0, "description": "CHECK (stock >= 0)"}
        }
    }
}

orders_validator = {
    "$jsonSchema": {
        "bsonType": "object",
        "required": ["_id", "customer_id", "country_id", "order_date", "canceled",
                     "total_amount", "total_items"],
        "additionalProperties": False,
        "properties": {
            "_id": {"bsonType": "string", "minLength": 1, "maxLength": 10,
                    "description": "order_id (PK) = InvoiceNo"},
            "customer_id": {"bsonType": "int", "description": "FK -> customers._id"},
            "country_id": {"bsonType": "int", "description": "FK -> countries._id"},
            "order_date": {"bsonType": "date"},
            "canceled": {"bsonType": "bool"},
            "total_amount": {"bsonType": "decimal"},
            "total_items": {"bsonType": "int"}
        }
    }
}

order_lines_validator = {
    "$jsonSchema": {
        "bsonType": "object",
        "required": ["_id", "order_id", "stock_code", "quantity", "unit_price"],
        "additionalProperties": False,
        "properties": {
            "_id": {"bsonType": "int", "description": "line_id (PK)"},
            "order_id": {"bsonType": "string", "minLength": 1, "maxLength": 10,
                         "description": "FK -> orders._id"},
            "stock_code": {"bsonType": "string", "minLength": 1, "maxLength": 12,
                           "description": "FK -> products._id"},
            # CHECK (quantity <> 0): negative quantity = return
            "quantity": {"bsonType": "int", "not": {"enum": [0]}},
            # CHECK (unit_price > 0)
            "unit_price": {"bsonType": "decimal", "minimum": 0, "exclusiveMinimum": True}
        }
    }
}

invoices_validator = {
    "$jsonSchema": {
        "bsonType": "object",
        "required": ["_id", "order_id", "invoice_date", "total_amount"],
        "additionalProperties": False,
        "properties": {
            "_id": {"bsonType": "string", "minLength": 1, "description": "invoice_no (PK)"},
            "order_id": {"bsonType": "string", "minLength": 1, "maxLength": 10,
                         "description": "FK -> orders._id (UNIQUE, 1:1)"},
            "invoice_date": {"bsonType": "date"},
            "total_amount": {"bsonType": "decimal"}
        }
    }
}

validators = {
    "countries": countries_validator,
    "locations": locations_validator,
    "customers": customers_validator,
    "products": products_validator,
    "orders": orders_validator,
    "order_lines": order_lines_validator,
    "invoices": invoices_validator,
}


# ----------------------------------------------------------------------
# Create the collections
# ----------------------------------------------------------------------

for name, validator in validators.items():

    db[name].drop()

    db.create_collection(
        name,
        validator=validator,
        validationLevel="strict",   # validate all inserts and updates
        validationAction="error"    # reject the invalid documents
    )
    print("Created collection:", name)


# ----------------------------------------------------------------------
# UNIQUE constraints (the PK is in _id, which is already unique)
# ----------------------------------------------------------------------

db["countries"].create_index("name", unique=True, name="uq_countries_name")
db["invoices"].create_index("order_id", unique=True, name="uq_invoices_order_id")


# ----------------------------------------------------------------------
# Check the collections, the validation and the indexes
# ----------------------------------------------------------------------

print("\nCollections in 'online_retail':")
for name in validators:
    options = db[name].options()
    print(f"- {name}: validationLevel={options.get('validationLevel')}, "
          f"validationAction={options.get('validationAction')}")

print("\nIndexes:")
for name in validators:
    print(f"- {name}: {list(db[name].index_information().keys())}")