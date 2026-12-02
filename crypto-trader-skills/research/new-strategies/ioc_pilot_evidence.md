# What the demo history establishes about attached IOC orders

The previous Trade 1 campaign recorded **236 acknowledged IOC limit orders on BTC, ETH, SOL and XRP**, each for three contracts. Every acknowledged order was a buy and echoed the planned stop, target and mark-price trigger. Of these orders, 204 filled completely and 32 canceled without a fill. The archived journal records verified protection for all 204 filled orders, and their average execution prices respected the original buy limit.

| Contract | Acknowledged buys | Fully filled | Partially filled | Canceled unfilled |
| --- | ---: | ---: | ---: | ---: |
| BTCUSD | 70 | 47 | 0 | 23 |
| ETHUSD | 64 | 61 | 0 | 3 |
| SOLUSD | 42 | 36 | 0 | 6 |
| XRPUSD | 60 | 60 | 0 | 0 |

These counts use the local legacy entry journal, filtered by India testnet product, IOC time-in-force and a returned order. They exclude DOGE and staged intents without an exchange order. A legacy fill is execution evidence for its own order. The divergence strategy’s signed basket, partial short protection, and its ten-minute results still need their own prospective account receipts. The public Delta order schema documents IOC, bracket fields and reduce-only orders. [Delta order API](https://docs.delta.exchange/#place-order)

The offline tests used an injected venue to exercise four protected long/short entries, a partial short with rollback, rejection, an accepted order with a lost reply, a changed input digest, a sell fill below the minimum approved price, and an incorrect maker role. Verified synthetic wallet results were −$0.08 for the four complete legs and −$0.04 for the partial basket. The rejected and never-submitted cases have no realized P&L. Actual venue timing, acknowledgement order, and execution fees can differ. [Full-path tests](ioc_live_checks.py) · [Signal, price and private receipt checks](ioc_pilot_checks.py)
