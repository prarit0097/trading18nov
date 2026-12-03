# The #4828 winner required more than 30 basis points of simulated price concession

Across the same seven previously priced native shorts, the only originally positive modeled basket required a common prior-close sell-price concession of at least **55.06608 basis points** to reach all four entry-minute candle highs. That threshold came from XRP. The same threshold also applied to the four exact opening prints. The four original preset comparisons stopped at 30 bp, so the winner remained unavailable under all four.

| Price concession from prior close | Four opening prices match | All four entry ranges reach their floors | Positive stressed upper bound on price-compatible baskets |
|---|---:|---:|---:|
| 0 bp | 1/7 | 4/7 | 0/4 |
| 3 bp | 2/7 | 4/7 | 0/4 |
| 4.5 bp | 2/7 | 4/7 | 0/4 |
| 30 bp | 6/7 | 6/7 | 0/6 |

The highest stressed upper bound under 30 bp was **−$0.30064** among the six price-compatible baskets. Its base after-cost upper bound was +$0.09808. The original unfavorable path and all other priced offers retain their original results. Three and 4.5 bp are the base and stressed execution-allowance sizes used for comparison. Thirty bp references the original spread check, with no increase to actual strategy limits.

The bounds retain the original brackets, relative clock and two-sided cost model. Independent rational arithmetic verified the 28 leg thresholds and all 112 tick-rounded floor comparisons. The zero-concession replay exactly reproduced the original published report. A one-minute trade range does not provide contemporaneous three-contract quote depth or order priority. No order or account P&L is present. [Registered thresholds](printed_concession_protocol.md) · [Result](printed_concession_results.json.gz) · [Replay](printed_concession.py) · [Original floor test](printed_floor_readout.md)
