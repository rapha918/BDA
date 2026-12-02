import pymongo
import time
from datetime import datetime

DATE_JAN_2011 = datetime(2011, 1, 1)
DATE_NOV_2011 = datetime(2011, 11, 1)
DATE_DEC_2011 = datetime(2011, 12, 1)

client = pymongo.MongoClient("mongodb://localhost:27017/")
db = client["online_retail_optimized"]

def run_query(title, collection, pipeline, limit_print=10):
    t0 = time.perf_counter()
    rows = list(db[collection].aggregate(pipeline, allowDiskUse=True))
    elapsed = round(time.perf_counter() - t0, 4)

    print(f"\n=== {title} ===")
    print(f"Rows: {len(rows)} | Time: {elapsed}s")
    for r in rows[:limit_print]:
        print(" ", r)
    if len(rows) > limit_print:
        print(f"  ... ({len(rows) - limit_print} more rows)")


# ======================================================================
# Q1: Highest total amount recorded on a single invoice (GBP)
# ======================================================================
q1 = [
    {"$group": {"_id": None, "highest_invoice_amount": {"$max": "$total_amount"}}},
    {"$project": {"_id": 0, "highest_invoice_amount": {"$toDouble": "$highest_invoice_amount"}}},
]


# ======================================================================
# Q2: Products with fewer than 1,500 units in stock
# ======================================================================
q2 = [
    {"$match": {"stock": {"$lt": 1500}}},
    {"$sort": {"stock": 1, "_id": 1}},
    {"$project": {"_id": 0, "stock_code": "$_id", "available_units": "$stock"}},
]


# ======================================================================
# Q3: Customers eligible for a premium offer (November 2011)
# ======================================================================
q3 = [
    {"$match": {
        "canceled": False,
        "order_date": {"$gte": DATE_NOV_2011, "$lt": DATE_DEC_2011},
        "total_amount": {"$gte": 100},
    }},
    {"$group": {
        "_id": "$user.user_id",
        "name": {"$first": "$user.name"},
        "highest_november_order_value": {"$max": "$total_amount"},
    }},
    {"$project": {
        "_id": 0,
        "customer_id": "$_id",
        "name": 1,
        "highest_november_order_value": {"$toDouble": "$highest_november_order_value"},
    }},
    {"$sort": {"highest_november_order_value": -1, "customer_id": 1}},
]


# ======================================================================
# Q4: Average order value and variation by country (Jan-Nov 2011)
# ======================================================================
q4 = [
    {"$match": {
        "canceled": False,
        "order_date": {"$gte": DATE_JAN_2011, "$lt": DATE_DEC_2011},
    }},
    {"$group": {
        "_id": "$country",
        "invoice_count": {"$sum": 1},
        "average_invoice_value": {"$avg": "$total_amount"},
        "standard_deviation": {"$stdDevPop": "$total_amount"},
    }},
    {"$match": {"invoice_count": {"$gte": 20}}},
    {"$project": {
        "_id": 0,
        "country": "$_id",
        "invoice_count": 1,
        "average_invoice_value": {"$toDouble": "$average_invoice_value"},
        "standard_deviation": {"$toDouble": "$standard_deviation"},
        "coefficient_of_variation": {
            "$multiply": [
                100,
                {"$divide": ["$standard_deviation", "$average_invoice_value"]},
            ]
        },
    }},
    {"$sort": {"average_invoice_value": -1, "country": 1}},
]


# ======================================================================
# Q5: Top 10 products gaining the most merchandise revenue share
#     month-over-month (Jan-Nov 2011, >= 10 distinct orders/month)
# ======================================================================
q5 = [
    {"$match": {
        "canceled": False,
        "order_date": {"$gte": DATE_JAN_2011, "$lt": DATE_DEC_2011},
    }},
    {"$unwind": "$items"},
    {"$match": {"items.stock_code": {"$regex": r"^\d"}}},
    {"$group": {
        "_id": {
            "stock_code": "$items.stock_code",
            "month": {"$month": "$order_date"},
        },
        "description": {"$first": "$items.description"},
        "revenue": {
            "$sum": {
                "$multiply": ["$items.quantity", "$items.unit_price"]
            }
        },
        "orders": {"$addToSet": "$_id"},
    }},
    {"$project": {
        "stock_code": "$_id.stock_code",
        "description": 1,
        "month": "$_id.month",
        "revenue": 1,
        "order_count": {"$size": "$orders"},
    }},
    {"$group": {
        "_id": "$month",
        "month_total_revenue": {"$sum": "$revenue"},
        "products": {"$push": "$$ROOT"},
    }},
    {"$unwind": "$products"},
    {"$match": {"products.order_count": {"$gte": 10}}},
    {"$project": {
        "stock_code": "$products.stock_code",
        "description": "$products.description",
        "month": "$_id",
        "share": {
            "$multiply": [
                100,
                {"$divide": ["$products.revenue", "$month_total_revenue"]},
            ]
        },
    }},
    {"$sort": {"stock_code": 1, "month": 1}},
    {"$group": {
        "_id": "$stock_code",
        "description": {"$first": "$description"},
        "months": {"$push": {"month": "$month", "share": "$share"}},
    }},
    {"$project": {
        "stock_code": "$_id",
        "description": 1,
        "pairs": {
            "$map": {
                "input": {"$range": [1, {"$size": "$months"}]},
                "as": "i",
                "in": {
                    "prev": {
                        "$arrayElemAt": [
                            "$months",
                            {"$subtract": ["$$i", 1]},
                        ]
                    },
                    "curr": {"$arrayElemAt": ["$months", "$$i"]},
                },
            }
        },
    }},
    {"$unwind": "$pairs"},
    {"$match": {
        "$expr": {
            "$eq": [
                "$pairs.curr.month",
                {"$add": ["$pairs.prev.month", 1]},
            ]
        }
    }},
    {"$project": {
        "_id": 0,
        "stock_code": 1,
        "description": 1,
        "prev_month": "$pairs.prev.month",
        "curr_month": "$pairs.curr.month",
        "share_prev": "$pairs.prev.share",
        "share_curr": "$pairs.curr.share",
        "increase_pp": {
            "$subtract": ["$pairs.curr.share", "$pairs.prev.share"]
        },
    }},
    {"$match": {"increase_pp": {"$gt": 0}}},
    {"$sort": {
        "curr_month": 1,
        "increase_pp": -1,
        "stock_code": 1,
    }},
    {"$group": {
        "_id": "$curr_month",
        "products": {"$push": "$$ROOT"},
    }},
    {"$project": {
        "products": {"$slice": ["$products", 10]},
    }},
    {"$unwind": "$products"},
    {"$replaceRoot": {"newRoot": "$products"}},
    {"$sort": {
        "curr_month": 1,
        "increase_pp": -1,
        "stock_code": 1,
    }},
]


# ======================================================================
# Q6: High-spending customers for a win-back campaign (1 Dec 2011)
#     At least 3 qualifying orders, above spending threshold,
#     and no purchase in the previous 60 days
# ======================================================================
q6 = [
    {"$match": {
        "canceled": False,
        "order_date": {"$gte": DATE_JAN_2011, "$lt": DATE_DEC_2011},
    }},
    {"$group": {
        "_id": "$user.user_id",
        "name": {"$first": "$user.name"},
        "location_id": {"$first": "$user.location_id"},
        "total_spending": {"$sum": "$total_amount"},
        "order_count": {"$sum": 1},
        "last_purchase": {"$max": "$order_date"},
    }},
    {"$match": {"order_count": {"$gte": 3}}},
    {"$group": {
        "_id": None,
        "customers": {"$push": "$$ROOT"},
        "max_spending": {"$max": "$total_spending"},
        "min_spending": {"$min": "$total_spending"},
    }},
    {"$unwind": "$customers"},
    {"$match": {
        "$expr": {
            "$gt": [
                "$customers.total_spending",
                {
                    "$divide": [
                        {"$add": ["$max_spending", "$min_spending"]},
                        2,
                    ]
                },
            ]
        }
    }},
    {"$addFields": {
        "days_since_last_purchase": {
            "$dateDiff": {
                "startDate": "$customers.last_purchase",
                "endDate": DATE_DEC_2011,
                "unit": "day",
            }
        }
    }},
    {"$match": {"days_since_last_purchase": {"$gte": 60}}},
    {"$lookup": {
        "from": "locations",
        "localField": "customers.location_id",
        "foreignField": "_id",
        "as": "location",
    }},
    {"$unwind": "$location"},
    {"$lookup": {
        "from": "countries",
        "localField": "location.country_id",
        "foreignField": "_id",
        "as": "country",
    }},
    {"$unwind": "$country"},
    {"$project": {
        "_id": 0,
        "customer_id": "$customers._id",
        "name": "$customers.name",
        "city": "$location.city",
        "country": "$country.name",
        "days_since_last_purchase": 1,
        "order_count": "$customers.order_count",
        "total_spending": {"$toDouble": "$customers.total_spending"},
    }},
    {"$sort": {"total_spending": -1, "customer_id": 1}},
]


# ======================================================================
# Q7: UK cities within 100 km of Manchester and registered customers
# ======================================================================
q7 = [
    {"$match": {"name": "United Kingdom"}},
    {"$lookup": {
        "from": "locations",
        "localField": "_id",
        "foreignField": "country_id",
        "as": "uk_locations",
    }},
    {"$addFields": {
        "manchester": {
            "$arrayElemAt": [
                {"$filter": {
                    "input": "$uk_locations",
                    "as": "loc",
                    "cond": {"$eq": ["$$loc.city", "Manchester"]},
                }},
                0,
            ]
        }
    }},
    {"$unwind": "$uk_locations"},
    {"$match": {
        "uk_locations.city": {"$ne": "Manchester"},
        "uk_locations.latitude": {"$ne": None},
        "uk_locations.longitude": {"$ne": None},
    }},
    {"$addFields": {
        "dlat": {
            "$degreesToRadians": {
                "$subtract": [
                    "$uk_locations.latitude",
                    "$manchester.latitude",
                ]
            }
        },
        "dlon": {
            "$degreesToRadians": {
                "$subtract": [
                    "$uk_locations.longitude",
                    "$manchester.longitude",
                ]
            }
        },
        "lat1": {"$degreesToRadians": "$manchester.latitude"},
        "lat2": {"$degreesToRadians": "$uk_locations.latitude"},
    }},
    {"$addFields": {
        "a": {
            "$add": [
                {"$pow": [
                    {"$sin": {"$divide": ["$dlat", 2]}},
                    2,
                ]},
                {"$multiply": [
                    {"$cos": "$lat1"},
                    {"$cos": "$lat2"},
                    {"$pow": [
                        {"$sin": {"$divide": ["$dlon", 2]}},
                        2,
                    ]},
                ]},
            ]
        }
    }},
    {"$addFields": {
        "distance_km": {
            "$multiply": [
                6371,
                2,
                {"$asin": {"$sqrt": {"$min": [1, "$a"]}}},
            ]
        }
    }},
    {"$match": {"distance_km": {"$lte": 100}}},
    {"$lookup": {
        "from": "users",
        "localField": "uk_locations._id",
        "foreignField": "location_id",
        "as": "city_users",
    }},
    {"$unwind": "$city_users"},
    {"$group": {
        "_id": "$uk_locations.city",
        "distance_km": {"$min": "$distance_km"},
        "customers": {"$addToSet": "$city_users._id"},
    }},
    {"$project": {
        "_id": 0,
        "city": "$_id",
        "distance_km": {"$round": ["$distance_km", 2]},
        "registered_customers": {"$size": "$customers"},
    }},
    {"$sort": {"distance_km": 1, "city": 1}},
]

if __name__ == "__main__":

    run_query("Q1 - Highest Invoice Amount", "orders", q1)
    run_query("Q2 - Products with Fewer than 1,500 Units in Stock", "products", q2)
    run_query("Q3 - Customers Eligible for Premium Offer (Nov 2011)", "orders", q3)
    run_query("Q4 - Average Order Value and Variation by Country (Jan-Nov 2011)", "orders", q4)
    run_query("Q5 - Top 10 Products Gaining the Most Merchandise Revenue Share (Jan-Nov 2011)", "orders", q5)
    run_query("Q6 - High-Spending Customers for Win-Back Campaign (1 Dec 2011)", "orders", q6)
    run_query("Q7 - UK Cities Within 100 km of Manchester", "countries", q7)
    client.close()