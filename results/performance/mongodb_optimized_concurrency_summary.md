# MongoDB (optimized model) concurrency summary

Environment: {"mongodb": "9.0.2", "python": "3.14.6", "os": "macOS-26.6.2-arm64-arm-64bit-Mach-O", "date": "2026-12-06T16:55:23", "clients": [1, 5, 10, 20], "repeat": 3, "stock": 100, "ops_per_client": 50, "max_retries": 5}

Every number is the median over the repeats. 'correct' is true only if it was true in every repeat (no lost or duplicated orders, stock never negative, totals equal the lines).

## Contended product, order inserted before the stock update

| clients | ok | rejected (no stock) | ops/s | p50 ms | p95 ms | retries | write conflicts | duplicate keys | gave up | correct |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 100 | 100 | 84.9 | 8.995 | 11.98 | 0 | 0 | 0 | 0 | yes |
| 5 | 100 | 100 | 266.7 | 8.949 | 37.136 | 74 | 74 | 0 | 0 | yes |
| 10 | 100 | 97 | 418.8 | 14.52 | 41.115 | 120 | 123 | 0 | 3 | yes |
| 20 | 100 | 92 | 445.1 | 22.928 | 74.458 | 236 | 244 | 0 | 8 | yes |

## Contended product, stock updated first

| clients | ok | rejected (no stock) | ops/s | p50 ms | p95 ms | retries | write conflicts | duplicate keys | gave up | correct |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 100 | 100 | 93.7 | 9.84 | 13.132 | 0 | 0 | 0 | 0 | yes |
| 5 | 100 | 99 | 232.9 | 10.394 | 45.09 | 90 | 91 | 0 | 1 | yes |
| 10 | 100 | 97 | 347.7 | 16.74 | 50.779 | 146 | 150 | 0 | 3 | yes |
| 20 | 100 | 92 | 560.9 | 19.149 | 56.709 | 233 | 241 | 0 | 8 | yes |

## Every client buys its own product

| clients | ok | rejected (no stock) | ops/s | p50 ms | p95 ms | retries | write conflicts | duplicate keys | gave up | correct |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 50 | 0 | 104.1 | 8.977 | 12.905 | 0 | 0 | 0 | 0 | yes |
| 5 | 250 | 0 | 490.9 | 9.807 | 12.867 | 0 | 0 | 0 | 0 | yes |
| 10 | 500 | 0 | 967.2 | 9.903 | 13.633 | 0 | 0 | 0 | 0 | yes |
| 20 | 1000 | 0 | 2091.8 | 8.601 | 12.745 | 0 | 0 | 0 | 0 | yes |

## Own products, order number = highest + 1

| clients | ok | rejected (no stock) | ops/s | p50 ms | p95 ms | retries | write conflicts | duplicate keys | gave up | correct |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 50 | 0 | 93.4 | 9.969 | 13.968 | 0 | 0 | 0 | 0 | yes |
| 5 | 240 | 0 | 207.6 | 9.924 | 54.184 | 195 | 205 | 0 | 10 | yes |
| 10 | 485 | 0 | 425.1 | 15.461 | 50.799 | 617 | 627 | 0 | 15 | yes |
| 20 | 876 | 0 | 535.6 | 17.896 | 62.89 | 2020 | 2141 | 0 | 124 | yes |

Data unchanged at the end: **True**