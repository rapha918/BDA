import pymongo

# ----------------------------------------------------------------------
# Configuration
# ----------------------------------------------------------------------

MONGO_URI = "mongodb://localhost:27017/"
DB_NAME = "online_retail_optimized"

client = pymongo.MongoClient(MONGO_URI)
db = client[DB_NAME]


# ----------------------------------------------------------------------
# Collection validators
# ----------------------------------------------------------------------

users_validator = {
    "$jsonSchema": {
        "bsonType": "object",
        "required": ["_id", "name", "location_id"],
        "additionalProperties": False,
        "properties": {
            "_id": {"bsonType": "int"},
            "name": {"bsonType": "string", "minLength": 1, "maxLength": 100},
            "location_id": {"bsonType": "int"}
        }
    }
}

locations_validator = {
    "$jsonSchema": {
        "bsonType": "object",
        "required": ["_id", "country_id", "city", "latitude", "longitude"],
        "additionalProperties": False,
        "properties": {
            "_id": {"bsonType": "int"},
            "country_id": {"bsonType": "int"},
            "city": {"bsonType": "string", "minLength": 1, "maxLength": 100},
            "latitude": {"bsonType": ["double", "null"], "minimum": -90, "maximum": 90},
            "longitude": {"bsonType": ["double", "null"], "minimum": -180, "maximum": 180}
        }
    }
}

countries_validator = {
    "$jsonSchema": {
        "bsonType": "object",
        "required": ["_id", "name"],
        "additionalProperties": False,
        "properties": {
            "_id": {"bsonType": "int"},
            "name": {"bsonType": "string", "minLength": 1, "maxLength": 60}
        }
    }
}

products_validator = {
    "$jsonSchema": {
        "bsonType": "object",
        "required": ["_id", "description", "current_price", "stock"],
        "additionalProperties": False,
        "properties": {
            "_id": {"bsonType": "string", "minLength": 1, "maxLength": 20},
            "description": {"bsonType": "string", "minLength": 1, "maxLength": 255},
            "current_price": {
                "bsonType": "decimal",
                "minimum": 0,
                "exclusiveMinimum": True
            },
            "stock": {"bsonType": "int", "minimum": 0}
        }
    }
}

orders_validator = {
    "$jsonSchema": {
        "bsonType": "object",
        "required": [
            "_id", "order_date", "canceled", "country",
            "user", "items", "invoice",
            "total_items", "total_amount"
        ],
        "additionalProperties": False,
        "properties": {
            "_id": {"bsonType": "int"},
            "order_date": {"bsonType": "date"},
            "canceled": {"bsonType": "bool"},
            "country": {"bsonType": "string", "minLength": 1},

            "user": {
                "bsonType": "object",
                "required": ["user_id", "name", "location_id"],
                "additionalProperties": False,
                "properties": {
                    "user_id": {"bsonType": "int"},
                    "name": {"bsonType": "string", "minLength": 1, "maxLength": 100},
                    "location_id": {"bsonType": "int"}
                }
            },

            "items": {
                "bsonType": "array",
                "minItems": 1,
                "items": {
                    "bsonType": "object",
                    "required": [
                        "stock_code", "description", "quantity", "unit_price"
                    ],
                    "additionalProperties": False,
                    "properties": {
                        "stock_code": {
                            "bsonType": "string",
                            "minLength": 1,
                            "maxLength": 20
                        },
                        "description": {
                            "bsonType": "string",
                            "minLength": 1,
                            "maxLength": 255
                        },
                        "quantity": {
                            "bsonType": "int",
                            "not": {"enum": [0]}
                        },
                        "unit_price": {
                            "bsonType": "decimal",
                            "minimum": 0,
                            "exclusiveMinimum": True    
                        }
                    }
                }
            },

            "invoice": {
                "bsonType": "object",
                "required": ["code", "created_at"],
                "additionalProperties": False,
                "properties": {
                    "code": {"bsonType": "string", "minLength": 1, "maxLength": 20},
                    "created_at": {"bsonType": "date"}
                }
            },

            "total_items": {"bsonType": "int"},
            "total_amount": {"bsonType": "decimal"}
        }
    }
}


# ----------------------------------------------------------------------
# Create collections
# ----------------------------------------------------------------------

validators = {
    "users": users_validator,
    "locations": locations_validator,
    "countries": countries_validator,
    "products": products_validator,
    "orders": orders_validator
}

for name, validator in validators.items():
    if name in db.list_collection_names():
        db.drop_collection(name)

    db.create_collection(
        name,
        validator=validator,
        validationLevel="strict",
        validationAction="error"
    )

    print("Created collection:", name)


# ----------------------------------------------------------------------
# Create indexes
# ----------------------------------------------------------------------

db["users"].create_index("location_id", name="idx_users_location")

db["locations"].create_index("country_id", name="idx_locations_country")

db["orders"].create_index(
    "user.user_id",
    name="idx_orders_user"
)

db["orders"].create_index("order_date", name="idx_orders_date")

# Multikey index: items is an array of embedded documents
db["orders"].create_index(
    "items.stock_code",
    name="idx_orders_items_stock_code"
)

# Compound index for Q3, Q4, Q5, Q6 (filter by canceled + order_date range)
db["orders"].create_index(
    [("canceled", 1), ("order_date", 1)],
    name="idx_orders_canceled_date"
)

# Index for Q7 (lookup country by name)
db["countries"].create_index("name", name="idx_countries_name")


# ----------------------------------------------------------------------
# Verify collections and indexes
# ----------------------------------------------------------------------

print("\nCollections:")
for name in validators:
    print("-", name)

print("\nIndexes:")
for name in validators:
    print(f"{name}: {list(db[name].index_information().keys())}")

client.close()