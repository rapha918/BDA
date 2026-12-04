-- =====================================================================
-- BDA 2026/2027 - Goal 4: rewritten queries (query improvements)
--
-- Each query here returns exactly the same rows and column names as the
-- query with the same number in queries/mysql_queries.sql. The benchmark
-- compares the results and reports any difference, and --compare-only
-- checks them without running the benchmark.
-- IMPORTANT: if a query in queries/mysql_queries.sql is changed, its rewrite
-- here must be changed to match.
-- Format: "-- @query N" and then the statement. No comment contains a
-- semicolon (the benchmark splits this file on them).
-- =====================================================================
USE online_retail;


-- @query 4
-- Q4 rewritten. The plan of the original shows that most of its time goes to
-- one invoices lookup per qualifying order (about 4700 of them). That join is
-- not needed: orders.total_amount and invoices.total_amount are equal for every
-- order (1-to-1, the invoice amount is copied from the order, and the loader and
-- the insert/update/cancel operations keep them equal). The query therefore
-- reads the amount from orders, which is answered from the covering index
-- idx_orders_canceled_date_cover alone (canceled, country_id and total_amount
-- are all in it). It also aggregates per country_id first and joins countries
-- only for the few countries that remain.
-- Trade-off: the result stays correct only while the two amounts are kept equal.
WITH per_country AS (
    SELECT o.country_id,
           COUNT(*)                   AS invoice_count,
           AVG(o.total_amount)        AS avg_invoice_value_gbp,
           STDDEV_POP(o.total_amount) AS std_dev_gbp
    FROM orders o
    WHERE o.canceled = 0
    GROUP BY o.country_id
    HAVING COUNT(*) >= 20
)
SELECT c.name AS country,
       p.invoice_count,
       p.avg_invoice_value_gbp,
       p.std_dev_gbp,
       100 * p.std_dev_gbp / p.avg_invoice_value_gbp AS coefficient_of_variation
FROM per_country p
JOIN countries c ON c.country_id = p.country_id
ORDER BY p.avg_invoice_value_gbp DESC, c.name ASC;


-- @query 5
-- Q5 rewritten. Two changes, the result is identical:
--   1. The original builds the line list (merch) once for month_total and once
--      for product_month, so the join of orders and order_lines is evaluated
--      twice. Here month_total is derived from product_month, so it runs once.
--   2. The original also joins products for every line, but every line has
--      exactly one product (order_lines.stock_code is NOT NULL, a foreign key
--      to the primary key products.stock_code), so that join neither removes
--      nor duplicates rows. It is dropped here. products is still joined at
--      the end to read the description of the 100 result rows.
-- A different rewrite that summed lines per (product, month, order) before
-- counting orders was tried and rejected: that grouping creates almost one
-- group per line, so it only added a second full aggregation.
WITH product_month AS (
    SELECT l.stock_code,
           MONTH(o.order_date)            AS sales_month,
           SUM(l.quantity * l.unit_price) AS product_revenue,
           COUNT(DISTINCT l.order_id)     AS distinct_order_count
    FROM order_lines l
    JOIN orders o ON o.order_id = l.order_id
    WHERE o.canceled = 0
      AND o.order_date >= '2011-01-01'
      AND o.order_date <  '2011-12-01'
      AND l.stock_code REGEXP '^[0-9]'   -- merchandise only (same rule as Q5)
    GROUP BY l.stock_code, MONTH(o.order_date)
),
month_total AS (
    SELECT sales_month,
           SUM(product_revenue) AS total_merchandise_revenue
    FROM product_month
    GROUP BY sales_month
),
shares AS (
    SELECT current_month.stock_code,
           current_month.sales_month,
           100.0 * previous_month.product_revenue
               / previous_total.total_merchandise_revenue AS share_previous_month,
           100.0 * current_month.product_revenue
               / current_total.total_merchandise_revenue AS share_current_month
    FROM product_month current_month
    JOIN product_month previous_month
      ON previous_month.stock_code = current_month.stock_code
     AND previous_month.sales_month = current_month.sales_month - 1
    JOIN month_total current_total
      ON current_total.sales_month = current_month.sales_month
    JOIN month_total previous_total
      ON previous_total.sales_month = previous_month.sales_month
    WHERE current_month.distinct_order_count >= 10
      AND previous_month.distinct_order_count >= 10
),
ranked AS (
    SELECT s.stock_code,
           s.sales_month,
           s.share_previous_month,
           s.share_current_month,
           s.share_current_month - s.share_previous_month AS increase_percentage_points,
           ROW_NUMBER() OVER (
               PARTITION BY s.sales_month
               ORDER BY s.share_current_month - s.share_previous_month DESC,
                        s.stock_code ASC
           ) AS rank_in_month
    FROM shares s
    WHERE s.share_current_month > s.share_previous_month
)
SELECT r.sales_month,
       r.rank_in_month,
       r.stock_code,
       p.description,
       r.share_previous_month,
       r.share_current_month,
       r.increase_percentage_points
FROM ranked r
JOIN products p ON p.stock_code = r.stock_code
WHERE r.rank_in_month <= 10
ORDER BY r.sales_month ASC, r.rank_in_month ASC;
