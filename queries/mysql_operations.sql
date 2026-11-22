USE online_retail;



SET @ins_user_id = 17419, @ins_country_id = 2,
    @ins_date = '2026-11-20 08:32:00', @ins_canceled = 0;

SELECT (SELECT MAX(order_id) FROM orders) AS max_order_id,
       (SELECT MAX(CAST(invoice_no AS UNSIGNED)) FROM invoices
         WHERE invoice_no REGEXP '^[0-9]+$') AS max_invoice_no;

START TRANSACTION;

INSERT INTO orders (user_id, country_id, order_date, canceled, total_amount, total_items)
VALUES (@ins_user_id, @ins_country_id, @ins_date, @ins_canceled, 0, 0);

SET @new_order_id = LAST_INSERT_ID();

INSERT INTO order_lines (order_id, stock_code, quantity, unit_price)
VALUES (@new_order_id, '10135', 2, (SELECT current_price FROM products WHERE stock_code = '10135')),
       (@new_order_id, '21661', 4, (SELECT current_price FROM products WHERE stock_code = '21661')),
       (@new_order_id, '23152', 6, (SELECT current_price FROM products WHERE stock_code = '23152'));

UPDATE orders o
JOIN (SELECT order_id,
             SUM(quantity * unit_price) AS amount,
             SUM(quantity)              AS items
      FROM order_lines
      WHERE order_id = @new_order_id
      GROUP BY order_id) t ON t.order_id = o.order_id
SET o.total_amount = t.amount,
    o.total_items  = t.items;

SELECT MAX(CAST(invoice_no AS UNSIGNED)) + 1 INTO @new_invoice_no
FROM invoices
WHERE invoice_no REGEXP '^[0-9]+$';

INSERT INTO invoices (invoice_no, order_id, invoice_date, total_amount)
SELECT CAST(@new_invoice_no AS CHAR), o.order_id, o.order_date, o.total_amount
FROM orders o
WHERE o.order_id = @new_order_id;


SELECT o.order_id, o.user_id, o.country_id, o.order_date, o.canceled,
       o.total_amount, o.total_items, i.invoice_no, i.total_amount AS invoice_total
FROM orders o
JOIN invoices i ON i.order_id = o.order_id
WHERE o.order_id = @new_order_id;


SELECT l.line_id, l.stock_code, l.quantity, l.unit_price
FROM order_lines l
WHERE l.order_id = @new_order_id
ORDER BY l.line_id;

COMMIT;







SET @u1_order_id = 592, @u1_new_quantity = 16,
    @u1_stock_code = '22969' COLLATE utf8mb4_unicode_ci;

SELECT o.order_id, l.stock_code, l.quantity, l.unit_price,
       o.total_amount AS order_total, o.total_items, i.total_amount AS invoice_total
FROM orders o
JOIN order_lines l ON l.order_id = o.order_id
JOIN invoices i    ON i.order_id = o.order_id
WHERE o.order_id = @u1_order_id AND l.stock_code = @u1_stock_code;

START TRANSACTION;

UPDATE order_lines
SET quantity = @u1_new_quantity
WHERE order_id = @u1_order_id AND stock_code = @u1_stock_code;

UPDATE orders o
JOIN (SELECT order_id,
             SUM(quantity * unit_price) AS amount,
             SUM(quantity)              AS items
      FROM order_lines
      WHERE order_id = @u1_order_id
      GROUP BY order_id) t ON t.order_id = o.order_id
SET o.total_amount = t.amount,
    o.total_items  = t.items;

UPDATE invoices i
JOIN orders o ON o.order_id = i.order_id
SET i.total_amount = o.total_amount
WHERE i.order_id = @u1_order_id;


SELECT o.order_id, l.stock_code, l.quantity, l.unit_price,
       o.total_amount AS order_total, o.total_items, i.total_amount AS invoice_total
FROM orders o
JOIN order_lines l ON l.order_id = o.order_id
JOIN invoices i    ON i.order_id = o.order_id
WHERE o.order_id = @u1_order_id AND l.stock_code = @u1_stock_code;

COMMIT;






SET @u2_user_id = 12517, @u2_location_id = 118;


SELECT u.user_id, u.name, u.location_id, l.city, c.name AS country
FROM users u
JOIN locations l ON l.location_id = u.location_id
JOIN countries c ON c.country_id = l.country_id
WHERE u.user_id = @u2_user_id;

START TRANSACTION;

UPDATE users
SET location_id = @u2_location_id
WHERE user_id = @u2_user_id;


SELECT u.user_id, u.name, u.location_id, l.city, c.name AS country
FROM users u
JOIN locations l ON l.location_id = u.location_id
JOIN countries c ON c.country_id = l.country_id
WHERE u.user_id = @u2_user_id;

COMMIT;









SET @u3_order_id = 131;


SELECT o.order_id, o.canceled, o.total_amount, o.total_items,
       i.invoice_no, i.total_amount AS invoice_total,
       (SELECT MIN(quantity) FROM order_lines WHERE order_id = o.order_id) AS min_line_quantity,
       (SELECT MAX(quantity) FROM order_lines WHERE order_id = o.order_id) AS max_line_quantity
FROM orders o
JOIN invoices i ON i.order_id = o.order_id
WHERE o.order_id = @u3_order_id;

START TRANSACTION;

UPDATE order_lines l
JOIN orders o ON o.order_id = l.order_id
SET l.quantity = -ABS(l.quantity)
WHERE l.order_id = @u3_order_id AND o.canceled = 0;

UPDATE orders
SET canceled     = 1,
    total_amount = -ABS(total_amount),
    total_items  = -ABS(total_items)
WHERE order_id = @u3_order_id AND canceled = 0;

UPDATE invoices i
JOIN orders o ON o.order_id = i.order_id
SET i.total_amount = o.total_amount
WHERE i.order_id = @u3_order_id;



SELECT o.order_id, o.canceled, o.total_amount, o.total_items,
       i.invoice_no, i.total_amount AS invoice_total,
       (SELECT MIN(quantity) FROM order_lines WHERE order_id = o.order_id) AS min_line_quantity,
       (SELECT MAX(quantity) FROM order_lines WHERE order_id = o.order_id) AS max_line_quantity
FROM orders o
JOIN invoices i ON i.order_id = o.order_id
WHERE o.order_id = @u3_order_id;

COMMIT;









SET @del_order_id = 5644;

SELECT (SELECT COUNT(*) FROM orders      WHERE order_id = @del_order_id) AS order_rows,
       (SELECT COUNT(*) FROM order_lines WHERE order_id = @del_order_id) AS line_rows,
       (SELECT COUNT(*) FROM invoices    WHERE order_id = @del_order_id) AS invoice_rows;

START TRANSACTION;

DELETE FROM order_lines WHERE order_id = @del_order_id;

DELETE FROM invoices WHERE order_id = @del_order_id;

DELETE FROM orders WHERE order_id = @del_order_id;

SELECT (SELECT COUNT(*) FROM orders      WHERE order_id = @del_order_id) AS order_rows,
       (SELECT COUNT(*) FROM order_lines WHERE order_id = @del_order_id) AS line_rows,
       (SELECT COUNT(*) FROM invoices    WHERE order_id = @del_order_id) AS invoice_rows;

COMMIT;
