# Spring 2022 Binance spot replay

All three preselected UTC sessions ran with the pinned source and the registered BTC/ETH basket. The accounting check independently rebuilt each top of book, inventory, fee allocation and marked wallet drawdown from archived quotes. The three spring sessions are independent and use the same hypothetical starting wallet.

| 2022 UTC date | Modeled fills | Partial ETH exits | Matched gross P&L | Matched net P&L | Sampled portfolio drawdown |
|---|---:|---:|---:|---:|---:|
| March 1 | 8 | 3 | 1.785357 USDT | 1.632746 USDT | 3.0994% |
| April 1 | 6 | 4 | 3.141433 USDT | 2.940086 USDT | 2.4235% |
| May 1 | 4 | 2 | 1.328765 USDT | 1.226445 USDT | 1.9638% |

None of the days offset an entire opening adjustment. The 0.1% taker fee and fill timing are model inputs. Exact session exchange info and the historical weighted-price check remain unverified. The strategy remains pending and the partial exits do not enter the scored result table. [Binance source market archive](https://docs.tardis.dev/historical-data-details/binance) · [FMZ strategy](https://www.fmz.com/strategy/329093)

Follow the [registered replay instructions](../round105-spring4925/README.md). After the three replay.json files are present in their dated scratch subdirectories, pass the scratch root, [archive manifest](../round105-spring4925/checkpoint.json) and desired output path to verify-spring.py.
