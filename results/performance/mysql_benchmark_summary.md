# MySQL performance summary

Environment: {"mysql": "8.0.46", "innodb_buffer_pool_mb": 128, "cpus_visible": 8, "python": "3.14.6", "os": "macOS-26.6.2-arm64-arm-64bit-Mach-O", "date": "2026-12-06T16:48:27", "repeat": 7, "dml_repeat": 3, "dml_ops": 2000, "dml_orders": 300}

Phases: baseline = original queries and only the automatic indexes, indexed = original queries with the added indexes, optimized = rewritten queries (performance/mysql_query_optimizations.sql) with the added indexes.



## Query times (median of warm runs)

| Query | rows | baseline ms | indexed ms | optimized ms | speed-up indexed | speed-up optimized | same result |
|---|---|---|---|---|---|---|---|
| Q1 | 1 | 0.959 | 0.050 | 0.056 | 19.18x | 17.12x | yes |
| Q2 | 170 | 1.017 | 0.202 | 0.203 | 5.03x | 5.01x | yes |
| Q3 | 519 | 3.045 | 1.772 | 1.461 | 1.72x | 2.08x | yes |
| Q4 | 6 | 9.982 | 9.873 | 1.697 | 1.01x | 5.88x | yes / yes (numeric noise up to 1.4e-07) |
| Q5 | 100 | 371.077 | 305.441 | 197.953 | 1.21x | 1.87x | yes |
| Q6 | 1 | 4.355 | 3.379 | 3.419 | 1.29x | 1.27x | yes |
| Q7 | 3 | 1.015 | 1.067 | 0.844 | 0.95x | 1.20x | yes |

## Insert / update / delete (median ms per operation)

| Operation | baseline | indexed | change |
|---|---|---|---|
| insert_order_with_5_lines_and_invoice | 0.2300 | 0.2600 | +13.0% |
| update_order_total | 0.0580 | 0.0600 | +3.4% |
| update_line_quantity | 0.0530 | 0.0640 | +20.8% |
| delete_line | 0.0500 | 0.0500 | +0.0% |

## Storage (MB)

| Table | data | index baseline | index with new indexes | extra |
|---|---|---|---|---|
| countries | 0.02 | 0.02 | 0.02 | +0.00 |
| locations | 0.05 | 0.02 | 0.02 | +0.00 |
| users | 0.11 | 0.06 | 0.06 | +0.00 |
| products | 0.25 | 0.00 | 0.08 | +0.08 |
| orders | 0.30 | 0.25 | 0.42 | +0.17 |
| invoices | 0.28 | 0.12 | 0.25 | +0.12 |
| order_lines | 4.52 | 5.03 | 7.02 | +1.98 |
| **total index** | | 5.50 | 7.86 | +2.36 |

## Indexes added

- `invoices.idx_invoices_total`: Q1 asks for MAX(total_amount). With this index MySQL reads the largest value from the end of the index instead of scanning every invoice.
- `products.idx_products_stock`: Q2 filters stock < 1500 and sorts by stock then stock_code. The index keeps entries in (stock, primary key) order, so MySQL reads only the matching range, already sorted, and never reads the table.
- `locations.idx_locations_coordinates`: The coordinates POINT is maintained from longitude and latitude by triggers. This R-tree index supports spatial bounding-box searches on locations.
- `orders.idx_orders_canceled_date_cover`: Q3, Q4 and Q6 select non-cancelled orders in a date range. canceled is an equality and order_date a range, so they come first. user_id, country_id and total_amount are the other columns those queries read, so the query is answered from the index alone (a covering index).
- `order_lines.idx_lines_order_cover`: Q5 finds qualifying orders and then reads their lines. The existing foreign key index only holds order_id, so every line needs a second read of the table. This index also holds stock_code, quantity and unit_price, which are all the columns Q5 uses. Note: order_id is the foreign key column, so InnoDB silently drops its own automatic index fk_lines_order and uses this one instead. The extra storage is therefore smaller than the size of this index. To drop it again, the benchmark first recreates fk_lines_order (otherwise MySQL error 1553).

Query plans: results/performance/mysql_plans/ (baseline_qN.txt, indexed_qN.txt and optimized_qN.txt).
