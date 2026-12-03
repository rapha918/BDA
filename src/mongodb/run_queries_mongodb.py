import time
from datetime import datetime
import pymongo
from bson.decimal128 import Decimal128

client = pymongo.MongoClient("mongodb://localhost:27017/")
db = client["online_retail"]

DATE_JAN_2011 = datetime(2011, 1, 1)
DATE_NOV_2011 = datetime(2011, 11, 1)
DATE_DEC_2011 = datetime(2011, 12, 1)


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
# Q2: Products with fewer than 1,500 units in stock (lowest first)
# ======================================================================
q2 = [
    {"$match": {"stock": {"$lt": 1500}}},
    {"$sort": {"stock": 1, "_id": 1}},
    {"$project": {"_id": 0, "stock_code": "$_id", "available_units": "$stock"}},
]


# ======================================================================
# Q3: Customers with a non-cancelled order >= £100 in November 2011
# ======================================================================
q3 = [
    {"$match": {
        "canceled": False,
        "order_date": {"$gte": DATE_NOV_2011, "$lt": DATE_DEC_2011},
        "total_amount": {"$gte": Decimal128("100")},
    }},
    {"$group": {"_id": "$user_id", "highest_november_order": {"$max": "$total_amount"}}},
    {"$lookup": {"from": "users", "localField": "_id", "foreignField": "_id", "as": "user"}},
    {"$unwind": "$user"},
    {"$project": {
        "_id": 0,
        "user_id": "$_id",
        "name": "$user.name",
        "highest_november_order": {"$toDouble": "$highest_november_order"},
    }},
    {"$sort": {"highest_november_order": -1, "user_id": 1}},
]


# ======================================================================
# Q4: Countries with >= 20 qualifying invoices (Jan-Nov 2011)
# ======================================================================
q4 = [
    {"$match": {
        "canceled": False,
        "order_date": {"$gte": DATE_JAN_2011, "$lt": DATE_DEC_2011},
    }},
    {"$lookup": {"from": "invoices", "localField": "_id", "foreignField": "order_id", "as": "inv"}},
    {"$unwind": "$inv"},
    {"$group": {
        "_id": "$country_id",
        "invoice_count": {"$sum": 1},
        "avg_invoice_value": {"$avg": "$inv.total_amount"},
        "std_dev": {"$stdDevPop": "$inv.total_amount"},
    }},
    {"$match": {"invoice_count": {"$gte": 20}}},
    {"$lookup": {"from": "countries", "localField": "_id", "foreignField": "_id", "as": "country"}},
    {"$unwind": "$country"},
    {"$project": {
        "_id": 0,
        "country": "$country.name",
        "invoice_count": 1,
        "avg_invoice_value": {"$toDouble": "$avg_invoice_value"},
        "std_dev": 1,
        "coefficient_of_variation": {
            "$multiply": [100, {"$divide": ["$std_dev", {"$toDouble": "$avg_invoice_value"}]}]
        },
    }},
    {"$sort": {"avg_invoice_value": -1, "country": 1}},
]


# ======================================================================
# Q5: Top 10 products that gained the most share of merchandise revenue
#     month-over-month (Jan-Nov 2011, >= 10 distinct orders/month)
# ======================================================================
q5 = [
    {"$match": {
        "canceled": False,
        "order_date": {"$gte": DATE_JAN_2011, "$lt": DATE_DEC_2011},
    }},
    {"$project": {"month": {"$month": "$order_date"}}},
    {"$lookup": {"from": "order_lines", "localField": "_id", "foreignField": "order_id", "as": "line"}},
    {"$unwind": "$line"},
    {"$match": {"line.stock_code": {"$regex": "^[0-9]"}}},
    {"$group": {
        "_id": {"stock_code": "$line.stock_code", "month": "$month"},
        "revenue": {"$sum": {"$multiply": ["$line.quantity", "$line.unit_price"]}},
        "orders_set": {"$addToSet": "$_id"},
    }},
    {"$project": {
        "stock_code": "$_id.stock_code",
        "month": "$_id.month",
        "revenue": {"$toDouble": "$revenue"},
        "order_count": {"$size": "$orders_set"},
    }},
    {"$group": {
        "_id": "$month",
        "month_total_revenue": {"$sum": "$revenue"},
        "products": {"$push": {
            "stock_code": "$stock_code",
            "revenue": "$revenue",
            "order_count": "$order_count",
        }},
    }},
    {"$unwind": "$products"},
    {"$match": {"products.order_count": {"$gte": 10}}},
    {"$project": {
        "_id": 0,
        "stock_code": "$products.stock_code",
        "month": "$_id",
        "share": {"$multiply": [100, {"$divide": ["$products.revenue", "$month_total_revenue"]}]},
    }},
    {"$sort": {"stock_code": 1, "month": 1}},
    {"$group": {
        "_id": "$stock_code",
        "months": {"$push": {"month": "$month", "share": "$share"}},
    }},
    {"$project": {
        "stock_code": "$_id",
        "pairs": {
            "$map": {
                "input": {"$range": [1, {"$size": "$months"}]},
                "as": "idx",
                "in": {
                    "prev": {"$arrayElemAt": ["$months", {"$subtract": ["$$idx", 1]}]},
                    "curr": {"$arrayElemAt": ["$months", "$$idx"]},
                },
            }
        },
    }},
    {"$unwind": "$pairs"},
    {"$match": {"$expr": {"$eq": ["$pairs.curr.month", {"$add": ["$pairs.prev.month", 1]}]}}},
    {"$project": {
        "_id": 0,
        "stock_code": 1,
        "prev_month": "$pairs.prev.month",
        "curr_month": "$pairs.curr.month",
        "share_prev": "$pairs.prev.share",
        "share_curr": "$pairs.curr.share",
        "increase_pp": {"$subtract": ["$pairs.curr.share", "$pairs.prev.share"]},
    }},
    {"$match": {"increase_pp": {"$gt": 0}}},
    {"$sort": {"curr_month": 1, "increase_pp": -1, "stock_code": 1}},
    {"$group": {
        "_id": "$curr_month",
        "products": {"$push": "$$ROOT"},
    }},
    {"$project": {"products": {"$slice": ["$products", 10]}}},
    {"$unwind": "$products"},
    {"$replaceRoot": {"newRoot": "$products"}},
    {"$lookup": {"from": "products", "localField": "stock_code", "foreignField": "_id", "as": "prod"}},
    {"$unwind": "$prod"},
    {"$project": {
        "stock_code": 1,
        "description": "$prod.description",
        "prev_month": 1,
        "curr_month": 1,
        "share_prev": 1,
        "share_curr": 1,
        "increase_pp": 1,
    }},
    {"$sort": {"curr_month": 1, "increase_pp": -1, "stock_code": 1}},
]


# ======================================================================
# Q6: High-spending win-back customers on 1 December 2011
# ======================================================================
q6 = [
    {"$match": {
        "canceled": False,
        "order_date": {"$gte": DATE_JAN_2011, "$lt": DATE_DEC_2011},
    }},
    {"$group": {
        "_id": "$user_id",
        "order_count": {"$sum": 1},
        "total_spending": {"$sum": "$total_amount"},
        "last_order": {"$max": "$order_date"},
    }},
    {"$match": {"order_count": {"$gte": 3}}},
    {"$group": {
        "_id": None,
        "max_spending": {"$max": "$total_spending"},
        "min_spending": {"$min": "$total_spending"},
        "customers": {"$push": "$$ROOT"},
    }},
    {"$addFields": {
        "threshold": {
            "$divide": [
                {"$add": [{"$toDouble": "$max_spending"}, {"$toDouble": "$min_spending"}]},
                2,
            ]
        }
    }},
    {"$unwind": "$customers"},
    {"$addFields": {
        "days_since_last_order": {
            "$dateDiff": {"startDate": "$customers.last_order", "endDate": DATE_DEC_2011, "unit": "day"}
        }
    }},
    {"$match": {
        "days_since_last_order": {"$gte": 60},
        "$expr": {"$gt": [{"$toDouble": "$customers.total_spending"}, "$threshold"]},
    }},
    {"$lookup": {"from": "users", "localField": "customers._id", "foreignField": "_id", "as": "user"}},
    {"$unwind": "$user"},
    {"$lookup": {"from": "locations", "localField": "user.location_id", "foreignField": "_id", "as": "loc"}},
    {"$unwind": "$loc"},
    {"$lookup": {"from": "countries", "localField": "loc.country_id", "foreignField": "_id", "as": "country"}},
    {"$unwind": "$country"},
    {"$project": {
        "_id": 0,
        "user_id": "$customers._id",
        "name": "$user.name",
        "city": "$loc.city",
        "country": "$country.name",
        "days_since_last_order": 1,
        "order_count": "$customers.order_count",
        "total_spending": {"$toDouble": "$customers.total_spending"},
    }},
    {"$sort": {"total_spending": -1, "user_id": 1}},
]


# ======================================================================
# Q7: UK cities within 100 km of Manchester with registered customers
# ======================================================================
q7 = [
    {"$match": {"name": "United Kingdom"}},
    {"$lookup": {"from": "locations", "localField": "_id", "foreignField": "country_id", "as": "uk_locs"}},
    {"$addFields": {
        "manchester": {
            "$arrayElemAt": [
                {"$filter": {
                    "input": "$uk_locs",
                    "as": "loc",
                    "cond": {"$eq": ["$$loc.city", "Manchester"]},
                }},
                0,
            ]
        }
    }},
    {"$unwind": "$uk_locs"},
    {"$match": {
        "uk_locs.city": {"$ne": "Manchester"},
        "uk_locs.latitude": {"$ne": None},
        "uk_locs.longitude": {"$ne": None},
    }},
    {"$addFields": {
        "dlat": {"$degreesToRadians": {"$subtract": ["$uk_locs.latitude", "$manchester.latitude"]}},
        "dlon": {"$degreesToRadians": {"$subtract": ["$uk_locs.longitude", "$manchester.longitude"]}},
        "lat1": {"$degreesToRadians": "$manchester.latitude"},
        "lat2": {"$degreesToRadians": "$uk_locs.latitude"},
    }},
    {"$addFields": {
        "a": {
            "$add": [
                {"$pow": [{"$sin": {"$divide": ["$dlat", 2]}}, 2]},
                {"$multiply": [
                    {"$cos": "$lat1"},
                    {"$cos": "$lat2"},
                    {"$pow": [{"$sin": {"$divide": ["$dlon", 2]}}, 2]},
                ]},
            ]
        }
    }},
    {"$addFields": {"distance_km": {"$multiply": [2 * 6371.0, {"$asin": {"$sqrt": "$a"}}]}}},
    {"$match": {"distance_km": {"$lte": 100}}},
    {"$lookup": {"from": "users", "localField": "uk_locs._id", "foreignField": "location_id", "as": "city_users"}},
    {"$project": {
        "_id": 0,
        "city": "$uk_locs.city",
        "distance_km": 1,
        "customer_count": {"$size": "$city_users"},
    }},
    {"$match": {"customer_count": {"$gt": 0}}},
    {"$sort": {"distance_km": 1, "city": 1}},
]


if __name__ == "__main__":
    run_query("Q1 - Highest Invoice Amount", "invoices", q1)
    run_query("Q2 - Low Stock Products (< 1500)", "products", q2)
    run_query("Q3 - November Premium Customers (>= £100)", "orders", q3)
    run_query("Q4 - Country Invoice Stats (>= 20 invoices)", "orders", q4)
    run_query("Q5 - Top 10 Monthly Revenue Share Gainers", "orders", q5)
    run_query("Q6 - High-Spending Win-Back Customers", "orders", q6)
    run_query("Q7 - UK Cities Within 100 km of Manchester", "countries", q7)
    client.close()