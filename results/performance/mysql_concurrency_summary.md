# MySQL concurrency summary

Environment: {"mysql": "8.0.46-0ubuntu0.24.04.5", "isolation": "REPEATABLE-READ", "innodb_lock_wait_timeout": 50, "session_lock_timeout_used": 5, "innodb_buffer_pool_mb": 128, "cpus_visible": 24, "python": "3.12.3", "os": "Linux-6.6.87.2-microsoft-standard-WSL2-x86_64-with-glibc2.39", "date": "2026-12-03T12:15:38", "clients": [1, 5, 10, 20], "repeat": 3, "stock": 100, "ops_per_client": 50, "duration_s": 5.0, "readers": 2, "reader_query": 5, "max_retries": 5}

Every number is the median over the repeats. 'correct' is true only if it was true in every repeat (no lost or duplicated orders, stock never negative, totals equal the lines).

## Contended product, line inserted before the stock update (Goal 3 order)

| clients | ok | rejected (no stock) | ops/s | p50 ms | p95 ms | retries | deadlocks | lock timeouts | duplicate keys | gave up | sold out exactly | correct |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 100 | 100 | 186.0 | 3.51 | 5.24 | 0 | 0 | 0 | 0 | 0 | yes | yes |
| 5 | 100 | 91 | 205.2 | 9.82 | 40.8 | 210 | 216 | 0 | 0 | 9 | yes | yes |
| 10 | 100 | 54 | 178.7 | 19.0 | 55.9 | 477 | 520 | 0 | 0 | 46 | yes | yes |
| 20 | 88 | 0 | 130.0 | 38.0 | 88.5 | 737 | 850 | 0 | 0 | 112 | no | yes |

## Contended product, stock updated first

| clients | ok | rejected (no stock) | ops/s | p50 ms | p95 ms | retries | deadlocks | lock timeouts | duplicate keys | gave up | sold out exactly | correct |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 100 | 100 | 257.3 | 3.52 | 4.94 | 0 | 0 | 0 | 0 | 0 | yes | yes |
| 5 | 100 | 100 | 252.7 | 17.2 | 21.7 | 0 | 0 | 0 | 0 | 0 | yes | yes |
| 10 | 100 | 100 | 264.5 | 35.1 | 37.3 | 0 | 0 | 0 | 0 | 0 | yes | yes |
| 20 | 100 | 100 | 262.2 | 70.3 | 73.3 | 0 | 0 | 0 | 0 | 0 | yes | yes |

## Every client buys its own product

| clients | ok | rejected (no stock) | ops/s | p50 ms | p95 ms | retries | deadlocks | lock timeouts | duplicate keys | gave up | correct |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 50 | 0 | 280.0 | 3.56 | 4.54 | 0 | 0 | 0 | 0 | 0 | yes |
| 5 | 250 | 0 | 784.3 | 6.10 | 8.52 | 0 | 0 | 0 | 0 | 0 | yes |
| 10 | 500 | 0 | 1030.5 | 9.63 | 13.1 | 0 | 0 | 0 | 0 | 0 | yes |
| 20 | 1000 | 0 | 1230.0 | 15.9 | 21.7 | 0 | 0 | 0 | 0 | 0 | yes |

## Own products, invoice number = highest + 1

| clients | ok | rejected (no stock) | ops/s | p50 ms | p95 ms | retries | deadlocks | lock timeouts | duplicate keys | gave up | correct |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 50 | 0 | 200.9 | 4.33 | 6.54 | 0 | 0 | 0 | 0 | 0 | yes |
| 5 | 201 | 0 | 172.6 | 6.28 | 44.2 | 418 | 0 | 0 | 467 | 49 | yes |
| 10 | 311 | 0 | 110.4 | 32.9 | 82.9 | 1552 | 0 | 0 | 1740 | 189 | yes |
| 20 | 447 | 0 | 68.1 | 74.3 | 170.1 | 3714 | 0 | 0 | 4265 | 553 | yes |

## Readers and writers

| writers | readers | writers alone ops/s | writers with readers ops/s | reader p50 alone ms | reader p50 with writers ms | reader p95 alone ms | reader p95 with writers ms | probe violations | correct |
|---|---|---|---|---|---|---|---|---|---|
| 1 | 2 | 270.3 | 232.3 | 369.2 | 366.4 | 408.1 | 427.0 | 0 | yes |
| 5 | 2 | 769.3 | 684.9 | 352.9 | 430.1 | 407.2 | 458.8 | 0 | yes |
| 10 | 2 | 583.5 | 554.1 | 357.4 | 429.5 | 439.9 | 449.9 | 0 | yes |
| 20 | 2 | 261.1 | 506.6 | 351.1 | 417.0 | 411.8 | 470.1 | 0 | yes |

Data unchanged at the end: **True**
