# MySQL performance summary

Environment: {"mysql": "8.0.46-0ubuntu0.24.04.5", "innodb_buffer_pool_mb": 128, "cpus_visible": 24, "python": "3.12.3", "os": "Linux-6.6.87.2-microsoft-standard-WSL2-x86_64-with-glibc2.39", "date": "2026-12-02T12:26:33", "repeat": 7, "dml_repeat": 3, "dml_ops": 2000, "dml_orders": 300}

Phases: baseline = original queries and only the automatic indexes, indexed = original queries with the added indexes, optimized = rewritten queries (performance/mysql_query_optimizations.sql) with the added indexes.



## Query times (median of warm runs)

| Query | rows | baseline ms | indexed ms | optimized ms | speed-up indexed | speed-up optimized | same result |
|---|---|---|---|---|---|---|---|
| Q1 | 1 | 0.657 | 0.111 | 0.093 | 5.92x | 7.06x | yes |
| Q2 | 170 | 0.956 | 0.649 | 0.612 | 1.47x | 1.56x | yes |
| Q3 | 519 | 3.234 | 2.527 | 2.559 | 1.28x | 1.26x | yes |
| Q4 | 6 | 8.563 | 9.754 | 1.658 | 0.88x | 5.16x | yes / yes (numeric noise up to 1.4e-07) |
| Q5 | 100 | 330.139 | 320.245 | 156.440 | 1.03x | 2.11x | yes |
| Q6 | 1 | 4.202 | 2.692 | 2.752 | 1.56x | 1.53x | yes |
| Q7 | 3 | 1.012 | 0.902 | 0.910 | 1.12x | 1.11x | yes |

## Insert / update / delete (median ms per operation)

| Operation | baseline | indexed | change |
|---|---|---|---|
| insert_order_with_5_lines_and_invoice | 0.5610 | 0.6030 | +7.5% |
| update_order_total | 0.1530 | 0.1650 | +7.8% |
| update_line_quantity | 0.1490 | 0.1770 | +18.8% |
| delete_line | 0.1380 | 0.1380 | +0.0% |

## Storage (MB)

| Table | data | index baseline | index with new indexes | extra |
|---|---|---|---|---|
| countries | 0.02 | 0.02 | 0.02 | +0.00 |
| locations | 0.02 | 0.02 | 0.02 | +0.00 |
| users | 0.11 | 0.06 | 0.06 | +0.00 |
| products | 0.25 | 0.00 | 0.08 | +0.08 |
| orders | 0.30 | 0.25 | 0.42 | +0.17 |
| invoices | 0.28 | 0.12 | 0.25 | +0.12 |
| order_lines | 4.52 | 5.03 | 7.02 | +1.98 |
| **total index** | | 5.50 | 7.86 | +2.36 |

## Indexes added

- `invoices.idx_invoices_total`: Q1 asks for MAX(total_amount). With this index MySQL reads the largest value from the end of the index instead of scanning every invoice.
- `products.idx_products_stock`: Q2 filters stock < 1500 and sorts by stock then stock_code. The index keeps entries in (stock, primary key) order, so MySQL reads only the matching range, already sorted, and never reads the table.
- `orders.idx_orders_canceled_date_cover`: Q3, Q4 and Q6 select non-cancelled orders in a date range. canceled is an equality and order_date a range, so they come first. user_id, country_id and total_amount are the other columns those queries read, so the query is answered from the index alone (a covering index).
- `order_lines.idx_lines_order_cover`: Q5 finds qualifying orders and then reads their lines. The existing foreign key index only holds order_id, so every line needs a second read of the table. This index also holds stock_code, quantity and unit_price, which are all the columns Q5 uses. Note: order_id is the foreign key column, so InnoDB silently drops its own automatic index fk_lines_order and uses this one instead. The extra storage is therefore smaller than the size of this index. To drop it again, the benchmark first recreates fk_lines_order (otherwise MySQL error 1553).

Query plans: results/performance/mysql_plans/ (baseline_qN.txt, indexed_qN.txt and optimized_qN.txt).
