USE online_retail;


SELECT p.stock_code,
       p.stock AS available_units
FROM products p
WHERE p.stock < 1500
ORDER BY p.stock ASC, p.stock_code ASC;





SELECT u.user_id,
       u.name,
       MAX(o.total_amount) AS highest_november_order
FROM orders o
JOIN users u ON u.user_id = o.user_id
WHERE o.canceled = 0
  AND o.order_date >= '2011-11-01'
  AND o.order_date <  '2011-12-01'
  AND o.total_amount >= 100
GROUP BY u.user_id, u.name
ORDER BY highest_november_order DESC, u.user_id ASC;





SELECT c.name AS country,
       COUNT(*) AS invoice_count,
       AVG(i.total_amount) AS avg_invoice_value,
       STDDEV_POP(i.total_amount) AS std_dev,
       100 * STDDEV_POP(i.total_amount) / AVG(i.total_amount) AS coefficient_of_variation
FROM invoices i
JOIN orders o    ON o.order_id = i.order_id
JOIN countries c ON c.country_id = o.country_id
WHERE o.canceled = 0
  AND o.order_date >= '2011-01-01'
  AND o.order_date <  '2011-12-01'
GROUP BY c.country_id, c.name
HAVING COUNT(*) >= 20
ORDER BY avg_invoice_value DESC, c.name ASC;



WITH merch AS (
    SELECT l.stock_code,
           l.order_id,
           MONTH(o.order_date)      AS m,
           l.quantity * l.unit_price AS revenue
    FROM order_lines l
    JOIN orders o ON o.order_id = l.order_id
    WHERE o.canceled = 0
      AND o.order_date >= '2011-10-01'
      AND o.order_date <  '2011-12-01'
      AND l.stock_code REGEXP '^[0-9]'
),
month_total AS (
    SELECT m, SUM(revenue) AS total_revenue
    FROM merch
    GROUP BY m
),
product_month AS (
    SELECT stock_code, m,
           SUM(revenue)             AS revenue,
           COUNT(DISTINCT order_id) AS order_count
    FROM merch
    GROUP BY stock_code, m
),
shares AS (
    SELECT po.stock_code,
           100 * po.revenue / mo.total_revenue AS share_october,
           100 * pn.revenue / mn.total_revenue AS share_november
    FROM product_month po
    JOIN product_month pn ON pn.stock_code = po.stock_code AND pn.m = 11
    JOIN month_total mo   ON mo.m = 10
    JOIN month_total mn   ON mn.m = 11
    WHERE po.m = 10
      AND po.order_count >= 10
      AND pn.order_count >= 10
)
SELECT s.stock_code,
       p.description,
       s.share_october,
       s.share_november,
       s.share_november - s.share_october AS increase_pp
FROM shares s
JOIN products p ON p.stock_code = s.stock_code
WHERE s.share_november - s.share_october > 0
ORDER BY increase_pp DESC, s.stock_code ASC
LIMIT 10;



WITH customers AS (
    SELECT o.user_id,
           COUNT(*)            AS order_count,
           SUM(o.total_amount) AS total_spending,
           MAX(o.order_date)   AS last_order
    FROM orders o
    WHERE o.canceled = 0
      AND o.order_date >= '2011-01-01'
      AND o.order_date <  '2011-12-01'
    GROUP BY o.user_id
    HAVING COUNT(*) >= 3
),
ranked AS (
    SELECT cu.*,
           ROW_NUMBER() OVER (ORDER BY cu.total_spending DESC, cu.user_id ASC) AS spend_rank,
           COUNT(*) OVER () AS customer_total
    FROM customers cu
)
SELECT r.user_id,
       u.name,
       l.city,
       c.name AS country,
       DATEDIFF('2011-12-01', DATE(r.last_order)) AS days_since_last_order,
       r.order_count,
       r.total_spending
FROM ranked r
JOIN users u     ON u.user_id = r.user_id
JOIN locations l ON l.location_id = u.location_id
JOIN countries c ON c.country_id = l.country_id
WHERE r.spend_rank <= (r.customer_total + 4) DIV 5
  AND DATEDIFF('2011-12-01', DATE(r.last_order)) >= 60
ORDER BY r.total_spending DESC, r.user_id ASC;




WITH eligible AS (
    SELECT DISTINCT l.order_id, l.stock_code
    FROM order_lines l
    JOIN orders o ON o.order_id = l.order_id
    WHERE o.canceled = 0
      AND o.order_date >= '2011-01-01'
      AND o.order_date <  '2011-12-01'
      AND l.stock_code REGEXP '^[0-9]'
),
order_total AS (
    SELECT COUNT(DISTINCT order_id) AS n
    FROM eligible
),
product_orders AS (
    SELECT stock_code, COUNT(*) AS order_count
    FROM eligible
    GROUP BY stock_code
),
pairs AS (
    SELECT a.stock_code AS code_a,
           b.stock_code AS code_b,
           COUNT(*)     AS shared_orders
    FROM eligible a
    JOIN eligible b ON b.order_id = a.order_id
                   AND b.stock_code > a.stock_code
    GROUP BY a.stock_code, b.stock_code
    HAVING COUNT(*) >= 50
)
SELECT pr.code_a,
       pa.description AS description_a,
       pr.code_b,
       pb.description AS description_b,
       pr.shared_orders,
       100 * pr.shared_orders / t.n AS support_pct,
       (pr.shared_orders * t.n) / (oa.order_count * ob.order_count) AS lift
FROM pairs pr
CROSS JOIN order_total t
JOIN product_orders oa ON oa.stock_code = pr.code_a
JOIN product_orders ob ON ob.stock_code = pr.code_b
JOIN products pa ON pa.stock_code = pr.code_a
JOIN products pb ON pb.stock_code = pr.code_b
ORDER BY lift DESC, pr.code_a ASC, pr.code_b ASC
LIMIT 10;
