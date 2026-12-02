

-- @index invoices.idx_invoices_total
-- Q1 asks for MAX(total_amount). With this index MySQL reads the largest
-- value from the end of the index instead of scanning every invoice.
CREATE INDEX idx_invoices_total ON invoices (total_amount);


-- @index products.idx_products_stock
-- Q2 filters stock < 1500 and sorts by stock then stock_code. The index
-- keeps entries in (stock, primary key) order, so MySQL reads only the
-- matching range, already sorted, and never reads the table.
CREATE INDEX idx_products_stock ON products (stock);


-- @index locations.idx_locations_coordinates
-- The coordinates POINT is maintained from longitude and latitude by triggers.
-- This R-tree index supports spatial bounding-box searches on locations.
CREATE SPATIAL INDEX idx_locations_coordinates ON locations (coordinates);


-- @index orders.idx_orders_canceled_date_cover
-- Q3, Q4 and Q6 select non-cancelled orders in a date range. canceled is an
-- equality and order_date a range, so they come first. user_id, country_id
-- and total_amount are the other columns those queries read, so the
-- query is answered from the index alone (a covering index).
CREATE INDEX idx_orders_canceled_date_cover
    ON orders (canceled, order_date, user_id, country_id, total_amount);


-- @index order_lines.idx_lines_order_cover
-- Q5 finds qualifying orders and then reads their lines. The existing
-- foreign key index only holds order_id, so every line needs a second read
-- of the table. This index also holds stock_code, quantity and unit_price,
-- which are all the columns Q5 uses.
-- Note: order_id is the foreign key column, so InnoDB silently drops its own
-- automatic index fk_lines_order and uses this one instead. The extra storage
-- is therefore smaller than the size of this index. To drop it again, the
-- benchmark first recreates fk_lines_order (otherwise MySQL error 1553).
CREATE INDEX idx_lines_order_cover
    ON order_lines (order_id, stock_code, quantity, unit_price);


-- Tried and removed: invoices(order_id, total_amount) for Q4. The plan of the
-- rewritten Q4 still uses the unique index uq_invoices_order for the 4221
-- invoice lookups (equal cost estimate), so the new index was never used. It
-- cost 0.27 MB and some write time for nothing.
