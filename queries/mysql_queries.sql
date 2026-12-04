USE online_retail;


-- @query 1
-- Q1. Highest total amount recorded on a single invoice, in GBP.
-- Tables: invoices
SELECT MAX(i.total_amount) AS highest_invoice_amount_gbp
FROM invoices i;


-- @query 2
-- Q2. Products with fewer than 1,500 units available, ordered from the
--     lowest stock level to the highest.
-- Tables: products
SELECT p.stock_code,
       p.stock AS available_units
FROM products p
WHERE p.stock < 1500
ORDER BY p.stock ASC, p.stock_code ASC;


-- @query 3
-- Q3. Customers with at least one non-cancelled November 2011 order worth
--     at least GBP 100. Return each customer's highest November order value.
-- Tables: orders, users
SELECT u.user_id,
       u.name,
       MAX(o.total_amount) AS highest_november_order_value_gbp
FROM orders o
JOIN users u ON u.user_id = o.user_id
WHERE o.canceled = 0
  AND o.order_date >= '2011-11-01'
  AND o.order_date <  '2011-12-01'
GROUP BY u.user_id, u.name
HAVING MAX(o.total_amount) >= 100
ORDER BY highest_november_order_value_gbp DESC, u.user_id ASC;


-- @query 4
-- Q4. Average invoice value and variation by order country.
--     Include countries with at least 20 non-cancelled invoices.
--     Coefficient of variation = 100 * population standard deviation / average.
--     No date restriction is applied because the requirement specifies none.
-- Tables: invoices, orders, countries
SELECT c.name AS country,
       COUNT(*) AS invoice_count,
       AVG(i.total_amount) AS avg_invoice_value_gbp,
       STDDEV_POP(i.total_amount) AS std_dev_gbp,
       100 * STDDEV_POP(i.total_amount) / AVG(i.total_amount) AS coefficient_of_variation
FROM invoices i
JOIN orders o    ON o.order_id = i.order_id
JOIN countries c ON c.country_id = o.country_id
WHERE o.canceled = 0
GROUP BY c.country_id, c.name
HAVING COUNT(*) >= 20
ORDER BY avg_invoice_value_gbp DESC, c.name ASC;


-- @query 5
-- Q5. For each month from February to November 2011, find the 10 products
--     with the largest positive increase in merchandise-revenue share
--     compared with the previous month. January supplies the baseline.
--     Product revenue = SUM(quantity * unit_price) over non-cancelled orders.
--     Only merchandise: stock codes starting with a digit (postage, manual
--     adjustments, discounts, fees and charges are not products).
--     Monthly total revenue includes all product merchandise before applying
--     the requirement of at least 10 distinct orders in each compared month.
--     Increase is measured in percentage points.
-- Tables: order_lines, orders, products
WITH merch AS (
    SELECT l.stock_code,
           l.order_id,
           MONTH(o.order_date) AS sales_month,
           l.quantity * l.unit_price AS line_revenue
    FROM order_lines l
    JOIN orders o  ON o.order_id = l.order_id
    JOIN products p ON p.stock_code = l.stock_code
    WHERE o.canceled = 0
      AND o.order_date >= '2011-01-01'
      AND o.order_date <  '2011-12-01'
      AND l.stock_code REGEXP '^[0-9]'   -- merchandise only (excludes POST, M, D, C2, DOT, CRUK, BANK CHARGES)
),
month_total AS (
    SELECT sales_month,
           SUM(line_revenue) AS total_merchandise_revenue
    FROM merch
    GROUP BY sales_month
),
product_month AS (
    SELECT stock_code,
           sales_month,
           SUM(line_revenue) AS product_revenue,
           COUNT(DISTINCT order_id) AS distinct_order_count
    FROM merch
    GROUP BY stock_code, sales_month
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


-- @query 6
-- Q6. Win-back candidates as of 1 December 2011.
--     Consider customers with at least 3 non-cancelled orders before that date.
--     Calculate total spending across their full available order history
--     before 1 December 2011 (not just January-November 2011).
--     Threshold = (highest customer total + lowest customer total) / 2.
--     Keep customers strictly above the threshold whose last purchase was
--     at least 60 calendar days before 1 December 2011.
-- Tables: orders, users, locations, countries
WITH customers AS (
    SELECT o.user_id,
           COUNT(*) AS order_count,
           SUM(o.total_amount) AS total_spending,
           MAX(o.order_date) AS last_purchase_date
    FROM orders o
    WHERE o.canceled = 0
      AND o.order_date < '2011-12-01'
    GROUP BY o.user_id
    HAVING COUNT(*) >= 3
),
with_threshold AS (
    SELECT cu.*,
           (MAX(cu.total_spending) OVER ()
            + MIN(cu.total_spending) OVER ()) / 2 AS spending_threshold
    FROM customers cu
)
SELECT w.user_id,
       u.name,
       l.city,
       c.name AS country,
       DATEDIFF('2011-12-01', DATE(w.last_purchase_date)) AS days_since_last_purchase,
       w.order_count,
       w.total_spending
FROM with_threshold w
JOIN users u     ON u.user_id = w.user_id
JOIN locations l ON l.location_id = u.location_id
JOIN countries c ON c.country_id = l.country_id
WHERE w.total_spending > w.spending_threshold
  AND DATEDIFF('2011-12-01', DATE(w.last_purchase_date)) >= 60
ORDER BY w.total_spending DESC, w.user_id ASC;


-- @query 7
-- Q7. UK cities (excluding Manchester) within 100 km of Manchester, with
--     the number of distinct registered customers assigned to each city.
--     Distance uses the haversine formula and the stored latitude/longitude,
--     with an Earth radius of 6,371 km.
-- Tables: locations, countries, users
WITH manchester AS (
    SELECT AVG(l.latitude) AS latitude,
           AVG(l.longitude) AS longitude
    FROM locations l
    JOIN countries c ON c.country_id = l.country_id
    WHERE c.name = 'United Kingdom'
      AND l.city = 'Manchester'
),
uk_cities AS (
    SELECT l.location_id,
           l.city,
           l.latitude,
           l.longitude,
           COUNT(DISTINCT u.user_id) AS customer_count
    FROM locations l
    JOIN countries c ON c.country_id = l.country_id
    JOIN users u     ON u.location_id = l.location_id
    WHERE c.name = 'United Kingdom'
      AND l.city <> 'Manchester'
    GROUP BY l.location_id, l.city, l.latitude, l.longitude
),
distances AS (
    SELECT uc.city,
           uc.customer_count,
           2 * 6371 * ASIN(SQRT(
               POWER(SIN(RADIANS(uc.latitude - m.latitude) / 2), 2)
             + COS(RADIANS(m.latitude)) * COS(RADIANS(uc.latitude))
               * POWER(SIN(RADIANS(uc.longitude - m.longitude) / 2), 2)
           )) AS distance_km
    FROM uk_cities uc
    CROSS JOIN manchester m
)
SELECT d.city,
       d.distance_km,
       d.customer_count
FROM distances d
WHERE d.distance_km <= 100
ORDER BY d.distance_km ASC, d.city ASC;
