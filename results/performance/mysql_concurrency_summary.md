# MySQL concurrency summary

Environment: {"mysql": "8.0.46", "isolation": "REPEATABLE-READ", "innodb_lock_wait_timeout": 50, "session_lock_timeout_used": 5, "innodb_buffer_pool_mb": 128, "cpus_visible": 8, "python": "3.14.6", "os": "macOS-26.6.2-arm64-arm-64bit-Mach-O", "date": "2026-12-06T16:51:39", "clients": [1, 5, 10, 20], "repeat": 3, "stock": 100, "ops_per_client": 50, "duration_s": 5.0, "readers": 2, "reader_query": 5, "max_retries": 5}

Every number is the median over the repeats. 'correct' is true only if it was true in every repeat (no lost or duplicated orders, stock never negative, totals equal the lines).

## Contended product, line inserted before the stock update (Goal 3 order)

| clients | ok | rejected (no stock) | ops/s | p50 ms | p95 ms | retries | deadlocks | lock timeouts | duplicate keys | gave up | sold out exactly | correct |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 100 | 100 | 1392.2 | 0.39 | 0.53 | 0 | 0 | 0 | 0 | 0 | yes | yes |
| 5 | 100 | 99 | 1747.6 | 0.60 | 4.25 | 59 | 59 | 0 | 0 | 1 | yes | yes |
| 10 | 100 | 92 | 1353.2 | 0.82 | 8.83 | 173 | 181 | 0 | 0 | 8 | yes | yes |
| 20 | 100 | 53 | 807.3 | 3.89 | 23.4 | 477 | 518 | 0 | 0 | 47 | yes | yes |

## Contended product, stock updated first

| clients | ok | rejected (no stock) | ops/s | p50 ms | p95 ms | retries | deadlocks | lock timeouts | duplicate keys | gave up | sold out exactly | correct |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 100 | 100 | 2022.5 | 0.37 | 0.50 | 0 | 0 | 0 | 0 | 0 | yes | yes |
| 5 | 100 | 100 | 2630.4 | 1.58 | 1.93 | 0 | 0 | 0 | 0 | 0 | yes | yes |
| 10 | 100 | 100 | 2616.0 | 3.15 | 3.51 | 0 | 0 | 0 | 0 | 0 | yes | yes |
| 20 | 100 | 100 | 2532.7 | 6.45 | 6.97 | 0 | 0 | 0 | 0 | 0 | yes | yes |

## Every client buys its own product

| clients | ok | rejected (no stock) | ops/s | p50 ms | p95 ms | retries | deadlocks | lock timeouts | duplicate keys | gave up | correct |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 50 | 0 | 2478.8 | 0.38 | 0.53 | 0 | 0 | 0 | 0 | 0 | yes |
| 5 | 250 | 0 | 6336.6 | 0.74 | 1.08 | 0 | 0 | 0 | 0 | 0 | yes |
| 10 | 500 | 0 | 5989.3 | 1.62 | 2.28 | 0 | 0 | 0 | 0 | 0 | yes |
| 20 | 1000 | 0 | 5658.0 | 3.31 | 5.25 | 0 | 0 | 0 | 0 | 0 | yes |

## Own products, invoice number = highest + 1

| clients | ok | rejected (no stock) | ops/s | p50 ms | p95 ms | retries | deadlocks | lock timeouts | duplicate keys | gave up | correct |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 50 | 0 | 519.6 | 1.86 | 2.35 | 0 | 0 | 0 | 0 | 0 | yes |
| 5 | 223 | 0 | 453.6 | 2.26 | 25.1 | 288 | 0 | 0 | 315 | 27 | yes |
| 10 | 372 | 0 | 397.4 | 3.01 | 34.0 | 1066 | 0 | 0 | 1198 | 128 | yes |
| 20 | 510 | 0 | 185.4 | 15.7 | 75.1 | 3304 | 0 | 0 | 3794 | 490 | yes |

## Readers and writers

| writers | readers | writers alone ops/s | writers with readers ops/s | reader p50 alone ms | reader p50 with writers ms | reader p95 alone ms | reader p95 with writers ms | probe violations | correct |
|---|---|---|---|---|---|---|---|---|---|
| 1 | 2 | 2722.8 | 1716.7 | 434.8 | 459.9 | 550.7 | 481.5 | 0 | yes |
| 5 | 2 | 4749.9 | 1735.8 | 445.8 | 467.7 | 591.5 | 578.3 | 0 | yes |
| 10 | 2 | 4855.5 | 2754.6 | 467.5 | 569.3 | 622.8 | 721.2 | 0 | yes |
| 20 | 2 | 5343.6 | 4174.4 | 490.6 | 921.0 | 616.3 | 1053.6 | 0 | yes |

Data unchanged at the end: **True**
