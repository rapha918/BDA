import os
import threading
import time
import mysql.connector

STOCK_CODE = "10135"
QTY_TO_BUY = 10


def get_conn():
    return mysql.connector.connect(
        host=os.getenv("MYSQL_HOST", "localhost"),
        port=int(os.getenv("MYSQL_PORT", "3306")),
        user=os.getenv("MYSQL_USER", "root"),
        password=os.getenv("MYSQL_PASSWORD", ""),
        database=os.getenv("MYSQL_DATABASE", "online_retail"),
        autocommit=False,
    )


def get_stock(stock_code):
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("SELECT stock FROM products WHERE stock_code = %s", (stock_code,))
    val = cur.fetchone()[0]
    cur.close()
    conn.close()
    return val


def set_stock(stock_code, value):
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("UPDATE products SET stock = %s WHERE stock_code = %s", (value, stock_code))
    conn.commit()
    cur.close()
    conn.close()


# ----------------------------------------------------------------------
# TESTE 1: UNSAFE UPDATE (Causa Lost Update)
# ----------------------------------------------------------------------
def unsafe_buy(stock_code, qty, delay):
    t0 = time.perf_counter()
    conn = get_conn()
    cur = conn.cursor()

    # 1. Reads current stock (without locking)
    cur.execute("SELECT stock FROM products WHERE stock_code = %s", (stock_code,))
    stock = cur.fetchone()[0]
    print(f"[{threading.current_thread().name}] Read stock = {stock}")

    # Simulates latency / processing
    time.sleep(delay)

    # 2. Calculates and updates the new stock (overwrites changes from other threads)
    new_stock = stock - qty
    cur.execute("UPDATE products SET stock = %s WHERE stock_code = %s", (new_stock, stock_code))
    conn.commit()
    elapsed = round(time.perf_counter() - t0, 3)
    print(f"[{threading.current_thread().name}] Updated stock to {new_stock} ({elapsed}s)")

    cur.close()
    conn.close()


# ----------------------------------------------------------------------
# TESTE 2: SAFE UPDATE (Previne Lost Update)
# ----------------------------------------------------------------------
def safe_buy(stock_code, qty, delay):
    t0 = time.perf_counter()
    conn = get_conn()
    cur = conn.cursor()

    # 1. Reads and locks the row until COMMIT (InnoDB row-level lock)
    cur.execute("SELECT stock FROM products WHERE stock_code = %s FOR UPDATE", (stock_code,))
    stock = cur.fetchone()[0]
    print(f"[{threading.current_thread().name}] Locked & read stock = {stock}")

    # Simulates processing while holding the lock
    time.sleep(delay)

    if stock >= qty:
        new_stock = stock - qty
        cur.execute("UPDATE products SET stock = %s WHERE stock_code = %s", (new_stock, stock_code))
        conn.commit()
        elapsed = round(time.perf_counter() - t0, 3)
        print(f"[{threading.current_thread().name}] Updated stock to {new_stock} ({elapsed}s)")
    else:
        conn.rollback()
        elapsed = round(time.perf_counter() - t0, 3)
        print(f"[{threading.current_thread().name}] Failed: insufficient stock ({elapsed}s)")

    cur.close()
    conn.close()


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
    run_test("TEST 2: SAFE CONCURRENT UPDATES (SELECT ... FOR UPDATE)", safe_buy, original_stock)

    # Restore the original stock to avoid corrupting the database
    set_stock(STOCK_CODE, original_stock)
    print(f"\nRestored original stock ({STOCK_CODE}) = {get_stock(STOCK_CODE)}")


if __name__ == "__main__":
    main()