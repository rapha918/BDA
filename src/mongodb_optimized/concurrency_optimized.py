
import pymongo
import threading
import time

STOCK_CODE = "10135"
QTY_TO_BUY = 10


def get_db():
    client = pymongo.MongoClient("mongodb://localhost:27017/")
    return client, client["online_retail_optimized"]


def get_stock(stock_code):
    client, db = get_db()
    val = db["products"].find_one({"_id": stock_code})["stock"]
    client.close()
    return val


def set_stock(stock_code, value):
    client, db = get_db()
    db["products"].update_one({"_id": stock_code}, {"$set": {"stock": value}})
    client.close()


# ----------------------------------------------------------------------
# TEST 1: UNSAFE UPDATE (Causes Lost Update)
# ----------------------------------------------------------------------
def unsafe_buy(stock_code, qty, delay):
    t0 = time.perf_counter()
    client, db = get_db()

    # 1. Read current stock
    doc = db["products"].find_one({"_id": stock_code})
    stock = doc["stock"]
    print(f"[{threading.current_thread().name}] Read stock = {stock}")

    # Simulates latency / processing
    time.sleep(delay)

    # 2. Calculate and save the new stock (overwrites changes from other threads)
    new_stock = stock - qty
    db["products"].update_one({"_id": stock_code}, {"$set": {"stock": new_stock}})
    elapsed = round(time.perf_counter() - t0, 3)
    print(f"[{threading.current_thread().name}] Updated stock to {new_stock} ({elapsed}s)")

    client.close()


# ----------------------------------------------------------------------
# TEST 2: SAFE UPDATE (Prevents Lost Update)
# ----------------------------------------------------------------------
def safe_buy(stock_code, qty, delay):
    t0 = time.perf_counter()
    client, db = get_db()

    # Simulates processing before the write
    time.sleep(delay)

    # Atomic update at the document level
    res = db["products"].update_one(
        {"_id": stock_code, "stock": {"$gte": qty}},
        {"$inc": {"stock": -qty}}
    )
    elapsed = round(time.perf_counter() - t0, 3)

    if res.modified_count == 1:
        current = db["products"].find_one({"_id": stock_code})["stock"]
        print(f"[{threading.current_thread().name}] Atomically decremented -{qty} -> stock = {current} ({elapsed}s)")
    else:
        print(f"[{threading.current_thread().name}] Failed: insufficient stock ({elapsed}s)")

    client.close()


def run_test(title, target_fn, initial_stock):
    print(f"\n{'=' * 60}\n{title}\n{'=' * 60}")
    set_stock(STOCK_CODE, initial_stock)
    print(f"Initial stock ({STOCK_CODE}) = {get_stock(STOCK_CODE)}")

    t1 = threading.Thread(target=target_fn, args=(STOCK_CODE, QTY_TO_BUY, 2), name="UserA")
    t2 = threading.Thread(target=target_fn, args=(STOCK_CODE, QTY_TO_BUY, 0), name="UserB")
    t3 = threading.Thread(target=target_fn, args=(STOCK_CODE, QTY_TO_BUY, 1), name="UserC")

    t_start = time.perf_counter()
    t1.start(); t2.start(); t3.start()
    t1.join(); t2.join(); t3.join()
    total_time = round(time.perf_counter() - t_start, 3)

    final_stock = get_stock(STOCK_CODE)
    expected_stock = initial_stock - (3 * QTY_TO_BUY)
    status = "CONSISTENT" if final_stock == expected_stock else "LOST UPDATE DETECTED"

    print(f"Final stock    = {final_stock} (Expected: {expected_stock}) -> {status}")
    print(f"Total elapsed  = {total_time}s")


def main():
    original_stock = get_stock(STOCK_CODE)

    run_test("TEST 1: UNSAFE CONCURRENT UPDATES (Read-Modify-Write)", unsafe_buy, original_stock)
    run_test("TEST 2: SAFE CONCURRENT UPDATES (Atomic $inc)", safe_buy, original_stock)

    # Restore the original stock to avoid corrupting the database
    set_stock(STOCK_CODE, original_stock)
    print(f"\nRestored original stock ({STOCK_CODE}) = {get_stock(STOCK_CODE)}")


if __name__ == "__main__":
    main()