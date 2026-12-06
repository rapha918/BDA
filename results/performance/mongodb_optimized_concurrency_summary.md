# MongoDB (optimized model) concurrency summary

Environment: {"mongodb": "9.0.2", "python": "3.14.7", "os": "Windows-11-10.0.26300-SP0", "date": "2026-12-05T23:36:21", "clients": [1, 5, 10, 20], "repeat": 3, "stock": 100, "ops_per_client": 50, "max_retries": 5}

Every number is the median over the repeats. 'correct' is true only if it was true in every repeat (no lost or duplicated orders, stock never negative, totals equal the lines).

## Contended product, order inserted before the stock update

| clients | ok | rejected (no stock) | ops/s | p50 ms | p95 ms | retries | write conflicts | duplicate keys | gave up | correct |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 100 | 100 | 300.4 | 2.056 | 3.961 | 0 | 0 | 0 | 0 | yes |
| 5 | 100 | 99 | 521.2 | 5.347 | 17.534 | 115 | 116 | 0 | 1 | yes |
| 10 | 100 | 91 | 518.9 | 7.905 | 34.12 | 226 | 235 | 0 | 9 | yes |
| 20 | 100 | 30 | 260.0 | 22.263 | 58.463 | 607 | 677 | 0 | 70 | yes |

## Contended product, stock updated first

| clients | ok | rejected (no stock) | ops/s | p50 ms | p95 ms | retries | write conflicts | duplicate keys | gave up | correct |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 100 | 100 | 410.3 | 1.836 | 3.055 | 0 | 0 | 0 | 0 | yes |
| 5 | 100 | 97 | 535.6 | 5.829 | 18.532 | 127 | 129 | 0 | 3 | yes |
| 10 | 100 | 85 | 498.6 | 8.666 | 29.429 | 255 | 270 | 0 | 15 | yes |
| 20 | 100 | 19 | 327.7 | 17.991 | 42.963 | 676 | 756 | 0 | 81 | yes |

## Every client buys its own product

| clients | ok | rejected (no stock) | ops/s | p50 ms | p95 ms | retries | write conflicts | duplicate keys | gave up | correct |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 50 | 0 | 540.5 | 1.751 | 3.061 | 0 | 0 | 0 | 0 | yes |
| 5 | 250 | 0 | 1653.6 | 2.887 | 4.101 | 0 | 0 | 0 | 0 | yes |
| 10 | 500 | 0 | 2420.8 | 3.882 | 5.607 | 0 | 0 | 0 | 0 | yes |
| 20 | 1000 | 0 | 2603.4 | 7.188 | 11.36 | 0 | 0 | 0 | 0 | yes |

## Own products, order number = highest + 1

| clients | ok | rejected (no stock) | ops/s | p50 ms | p95 ms | retries | write conflicts | duplicate keys | gave up | correct |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 50 | 0 | 442.7 | 2.089 | 3.293 | 0 | 0 | 0 | 0 | yes |
| 5 | 244 | 0 | 514.6 | 6.132 | 24.605 | 303 | 308 | 0 | 6 | yes |
| 10 | 414 | 0 | 398.9 | 10.969 | 38.656 | 1145 | 1231 | 0 | 86 | yes |
| 20 | 504 | 0 | 177.8 | 29.152 | 75.554 | 3544 | 4040 | 0 | 496 | yes |

Data unchanged at the end: **True**