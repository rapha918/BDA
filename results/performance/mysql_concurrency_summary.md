# MySQL concurrency summary

Environment: {"mysql": "8.0.46", "isolation": "REPEATABLE-READ", "innodb_lock_wait_timeout": 50, "session_lock_timeout_used": 5, "innodb_buffer_pool_mb": 128, "cpus_visible": 8, "python": "3.14.6", "os": "macOS-26.6.2-arm64-arm-64bit-Mach-O", "date": "2026-12-05T23:55:14", "clients": [1, 5, 10, 20], "repeat": 3, "stock": 100, "ops_per_client": 50, "duration_s": 5.0, "readers": 2, "reader_query": 5, "max_retries": 5}

Every number is the median over the repeats. 'correct' is true only if it was true in every repeat (no lost or duplicated orders, stock never negative, totals equal the lines).

## Contended product, line inserted before the stock update (Goal 3 order)

| clients | ok | rejected (no stock) | ops/s | p50 ms | p95 ms | retries | deadlocks | lock timeouts | duplicate keys | gave up | sold out exactly | correct |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 100 | 100 | 1455.5 | 0.37 | 0.54 | 0 | 0 | 0 | 0 | 0 | yes | yes |
| 5 | 100 | 98 | 1768.1 | 0.60 | 4.57 | 59 | 61 | 0 | 0 | 2 | yes | yes |
| 10 | 100 | 92 | 1330.1 | 0.84 | 12.7 | 176 | 184 | 0 | 0 | 8 | yes | yes |
| 20 | 100 | 57 | 838.7 | 3.73 | 22.2 | 438 | 481 | 0 | 0 | 43 | yes | yes |

## Contended product, stock updated first

| clients | ok | rejected (no stock) | ops/s | p50 ms | p95 ms | retries | deadlocks | lock timeouts | duplicate keys | gave up | sold out exactly | correct |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 100 | 100 | 2017.3 | 0.36 | 0.52 | 0 | 0 | 0 | 0 | 0 | yes | yes |
| 5 | 100 | 100 | 2737.0 | 1.52 | 1.74 | 0 | 0 | 0 | 0 | 0 | yes | yes |
| 10 | 100 | 100 | 2612.9 | 3.03 | 4.20 | 0 | 0 | 0 | 0 | 0 | yes | yes |
| 20 | 100 | 100 | 2555.7 | 6.13 | 7.75 | 0 | 0 | 0 | 0 | 0 | yes | yes |

## Every client buys its own product

| clients | ok | rejected (no stock) | ops/s | p50 ms | p95 ms | retries | deadlocks | lock timeouts | duplicate keys | gave up | correct |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 50 | 0 | 2507.5 | 0.37 | 0.51 | 0 | 0 | 0 | 0 | 0 | yes |
| 5 | 250 | 0 | 6505.8 | 0.74 | 0.99 | 0 | 0 | 0 | 0 | 0 | yes |
| 10 | 500 | 0 | 5816.3 | 1.65 | 2.36 | 0 | 0 | 0 | 0 | 0 | yes |
| 20 | 1000 | 0 | 5654.1 | 3.35 | 5.30 | 0 | 0 | 0 | 0 | 0 | yes |

## Own products, invoice number = highest + 1

| clients | ok | rejected (no stock) | ops/s | p50 ms | p95 ms | retries | deadlocks | lock timeouts | duplicate keys | gave up | correct |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 50 | 0 | 502.5 | 1.85 | 2.45 | 0 | 0 | 0 | 0 | 0 | yes |
| 5 | 223 | 0 | 443.3 | 2.37 | 22.8 | 275 | 0 | 0 | 302 | 27 | yes |
| 10 | 373 | 0 | 388.7 | 3.35 | 35.5 | 1087 | 0 | 0 | 1208 | 127 | yes |
| 20 | 489 | 0 | 173.4 | 13.6 | 80.1 | 3298 | 0 | 0 | 3809 | 511 | yes |

## Readers and writers

| writers | readers | writers alone ops/s | writers with readers ops/s | reader p50 alone ms | reader p50 with writers ms | reader p95 alone ms | reader p95 with writers ms | probe violations | correct |
|---|---|---|---|---|---|---|---|---|---|
| 1 | 2 | 2633.0 | 1087.6 | 433.2 | 450.8 | 610.3 | 566.0 | 0 | yes |
| 5 | 2 | 5128.9 | 1744.9 | 442.4 | 463.9 | 598.6 | 630.7 | 0 | yes |
| 10 | 2 | 5869.8 | 4778.9 | 456.4 | 866.7 | 553.3 | 931.5 | 0 | yes |
| 20 | 2 | 5429.4 | 4337.0 | 468.5 | 894.5 | 547.3 | 997.0 | 0 | yes |

Data unchanged at the end: **True**
