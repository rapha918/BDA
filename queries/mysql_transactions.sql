USE online_retail;


-- @scenario 1 - INSERT 1 - SUCCESS - place an order and reduce the stock of its products
-- @expect success
-- For each product the line is added and the stock is reduced.
-- Then the order total and the invoice are created.
SET @q1 = 2, @q2 = 4, @q3 = 6;
SET @t_user_id = 17419, @t_country_id = 2, @t_date = '2026-11-20 08:32:00';

-- @show BEFORE: stock check (enough = 1 means the stock covers the quantity)
SELECT stock_code, stock,
       CASE stock_code WHEN '10135' THEN @q1 WHEN '21661' THEN @q2 ELSE @q3 END AS quantity_ordered,
       stock >= CASE stock_code WHEN '10135' THEN @q1 WHEN '21661' THEN @q2 ELSE @q3 END AS enough
FROM products
WHERE stock_code IN ('10135', '21661', '23152')
ORDER BY stock_code;

START TRANSACTION;

INSERT INTO orders (user_id, country_id, order_date, canceled, total_amount, total_items)
VALUES (@t_user_id, @t_country_id, @t_date, 0, 0, 0);

SET @t_order_id = LAST_INSERT_ID();

INSERT INTO order_lines (order_id, stock_code, quantity, unit_price)
VALUES (@t_order_id, '10135', @q1, (SELECT current_price FROM products WHERE stock_code = '10135'));

UPDATE products SET stock = stock - @q1 WHERE stock_code = '10135';

INSERT INTO order_lines (order_id, stock_code, quantity, unit_price)
VALUES (@t_order_id, '21661', @q2, (SELECT current_price FROM products WHERE stock_code = '21661'));

UPDATE products SET stock = stock - @q2 WHERE stock_code = '21661';

INSERT INTO order_lines (order_id, stock_code, quantity, unit_price)
VALUES (@t_order_id, '23152', @q3, (SELECT current_price FROM products WHERE stock_code = '23152'));

UPDATE products SET stock = stock - @q3 WHERE stock_code = '23152';

UPDATE orders o
JOIN (SELECT order_id,
             SUM(quantity * unit_price) AS amount,
             SUM(quantity)              AS items
      FROM order_lines
      WHERE order_id = @t_order_id
      GROUP BY order_id) t ON t.order_id = o.order_id
SET o.total_amount = t.amount,
    o.total_items  = t.items;

SELECT MAX(CAST(invoice_no AS UNSIGNED)) + 1 INTO @t_invoice_no
FROM invoices
WHERE invoice_no REGEXP '^[0-9]+$';

INSERT INTO invoices (invoice_no, order_id, invoice_date, total_amount)
SELECT CAST(@t_invoice_no AS CHAR), o.order_id, o.order_date, o.total_amount
FROM orders o
WHERE o.order_id = @t_order_id;

-- @show AFTER (inside the transaction): the new order and its invoice
SELECT o.order_id, o.total_amount, o.total_items,
       i.invoice_no, i.total_amount AS invoice_total
FROM orders o
JOIN invoices i ON i.order_id = o.order_id
WHERE o.order_id = @t_order_id;

-- @show AFTER (inside the transaction): stock of the three products
SELECT stock_code, stock FROM products
WHERE stock_code IN ('10135', '21661', '23152')
ORDER BY stock_code;

COMMIT;


-- @scenario 2 - INSERT 2 - FAILURE - failed order, not enough stock
-- @expect failure 3819
-- Sheet: user 17430, country 30, 2026-11-24 09:05:00, product 20772,
-- quantity 1200, price taken from the product (2.55).
-- The product has 1197 units, so the stock update would make the stock
-- negative and MySQL rejects it with error 3819. The order and its line are
-- already in the open transaction at that point. ROLLBACK must remove them,
-- so the order is not created.
SET @q1 = 1200;
SET @t_user_id = 17430, @t_country_id = 30, @t_date = '2026-11-24 09:05:00';

-- @show BEFORE: stock check (enough = 0 means the stock does not cover the quantity)
SELECT stock_code, stock, @q1 AS quantity_ordered, stock >= @q1 AS enough
FROM products
WHERE stock_code = '20772';

START TRANSACTION;

INSERT INTO orders (user_id, country_id, order_date, canceled, total_amount, total_items)
VALUES (@t_user_id, @t_country_id, @t_date, 0, 0, 0);

SET @t_order_id = LAST_INSERT_ID();

INSERT INTO order_lines (order_id, stock_code, quantity, unit_price)
VALUES (@t_order_id, '20772', @q1, (SELECT current_price FROM products WHERE stock_code = '20772'));

UPDATE products SET stock = stock - @q1 WHERE stock_code = '20772';

UPDATE orders o
JOIN (SELECT order_id,
             SUM(quantity * unit_price) AS amount,
             SUM(quantity)              AS items
      FROM order_lines
      WHERE order_id = @t_order_id
      GROUP BY order_id) t ON t.order_id = o.order_id
SET o.total_amount = t.amount,
    o.total_items  = t.items;

SELECT MAX(CAST(invoice_no AS UNSIGNED)) + 1 INTO @t_invoice_no
FROM invoices
WHERE invoice_no REGEXP '^[0-9]+$';

INSERT INTO invoices (invoice_no, order_id, invoice_date, total_amount)
SELECT CAST(@t_invoice_no AS CHAR), o.order_id, o.order_date, o.total_amount
FROM orders o
WHERE o.order_id = @t_order_id;

COMMIT;


-- @scenario 3 - EXTRA - FAILURE - not enough stock for the last of three products
-- @expect failure 3819
-- The last product is ordered in a quantity of stock + 1, so the stock update
-- would make the stock negative and MySQL rejects it with error 3819.
-- By then the order, its three lines and the stock changes of the first two
-- products are already in the open transaction. ROLLBACK must remove them.
SET @q1 = 2, @q2 = 4;
SET @q3 = (SELECT stock + 1 FROM products WHERE stock_code = '23152');
SET @t_user_id = 17419, @t_country_id = 2, @t_date = '2026-11-20 08:32:00';

START TRANSACTION;

INSERT INTO orders (user_id, country_id, order_date, canceled, total_amount, total_items)
VALUES (@t_user_id, @t_country_id, @t_date, 0, 0, 0);

SET @t_order_id = LAST_INSERT_ID();

INSERT INTO order_lines (order_id, stock_code, quantity, unit_price)
VALUES (@t_order_id, '10135', @q1, (SELECT current_price FROM products WHERE stock_code = '10135'));

UPDATE products SET stock = stock - @q1 WHERE stock_code = '10135';

INSERT INTO order_lines (order_id, stock_code, quantity, unit_price)
VALUES (@t_order_id, '21661', @q2, (SELECT current_price FROM products WHERE stock_code = '21661'));

UPDATE products SET stock = stock - @q2 WHERE stock_code = '21661';

INSERT INTO order_lines (order_id, stock_code, quantity, unit_price)
VALUES (@t_order_id, '23152', @q3, (SELECT current_price FROM products WHERE stock_code = '23152'));

UPDATE products SET stock = stock - @q3 WHERE stock_code = '23152';

UPDATE orders o
JOIN (SELECT order_id,
             SUM(quantity * unit_price) AS amount,
             SUM(quantity)              AS items
      FROM order_lines
      WHERE order_id = @t_order_id
      GROUP BY order_id) t ON t.order_id = o.order_id
SET o.total_amount = t.amount,
    o.total_items  = t.items;

SELECT MAX(CAST(invoice_no AS UNSIGNED)) + 1 INTO @t_invoice_no
FROM invoices
WHERE invoice_no REGEXP '^[0-9]+$';

INSERT INTO invoices (invoice_no, order_id, invoice_date, total_amount)
SELECT CAST(@t_invoice_no AS CHAR), o.order_id, o.order_date, o.total_amount
FROM orders o
WHERE o.order_id = @t_order_id;

COMMIT;


-- @scenario 4 - EXTRA - FAILURE - the last product does not exist
-- @expect failure
-- The third product code is not in the products table, so its price lookup
-- returns NULL and the order line is rejected (error 1048 for the NULL price,
-- the foreign key on stock_code would reject it as well).
-- By then the order, two lines and two stock changes are already in the open
-- transaction. ROLLBACK must remove them.
SET @q1 = 2, @q2 = 4, @q3 = 6;
SET @t_user_id = 17419, @t_country_id = 2, @t_date = '2026-11-20 08:32:00';

START TRANSACTION;

INSERT INTO orders (user_id, country_id, order_date, canceled, total_amount, total_items)
VALUES (@t_user_id, @t_country_id, @t_date, 0, 0, 0);

SET @t_order_id = LAST_INSERT_ID();

INSERT INTO order_lines (order_id, stock_code, quantity, unit_price)
VALUES (@t_order_id, '10135', @q1, (SELECT current_price FROM products WHERE stock_code = '10135'));

UPDATE products SET stock = stock - @q1 WHERE stock_code = '10135';

INSERT INTO order_lines (order_id, stock_code, quantity, unit_price)
VALUES (@t_order_id, '21661', @q2, (SELECT current_price FROM products WHERE stock_code = '21661'));

UPDATE products SET stock = stock - @q2 WHERE stock_code = '21661';

INSERT INTO order_lines (order_id, stock_code, quantity, unit_price)
VALUES (@t_order_id, 'NO-SUCH-PRODUCT', @q3, (SELECT current_price FROM products WHERE stock_code = 'NO-SUCH-PRODUCT'));

UPDATE products SET stock = stock - @q3 WHERE stock_code = 'NO-SUCH-PRODUCT';

UPDATE orders o
JOIN (SELECT order_id,
             SUM(quantity * unit_price) AS amount,
             SUM(quantity)              AS items
      FROM order_lines
      WHERE order_id = @t_order_id
      GROUP BY order_id) t ON t.order_id = o.order_id
SET o.total_amount = t.amount,
    o.total_items  = t.items;

SELECT MAX(CAST(invoice_no AS UNSIGNED)) + 1 INTO @t_invoice_no
FROM invoices
WHERE invoice_no REGEXP '^[0-9]+$';

INSERT INTO invoices (invoice_no, order_id, invoice_date, total_amount)
SELECT CAST(@t_invoice_no AS CHAR), o.order_id, o.order_date, o.total_amount
FROM orders o
WHERE o.order_id = @t_order_id;

COMMIT;
