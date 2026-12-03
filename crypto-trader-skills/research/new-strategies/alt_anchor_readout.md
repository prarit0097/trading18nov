# BTC-confirmed four-altcoin test

Replacing BTC with DOGE increased the number of signals affordable at the reference marks from 46 of 71 to 71 of 71. It did little for access to trading prices. Only one four-coin basket had a measurable entry and exit under the registered rules. The candidate does not qualify for the paper loop.

Each basket held three Delta contracts apiece of ETH, SOL, XRP and DOGE. This represented 0.03 ETH, 3 SOL, 3 XRP and 300 DOGE. BTC supplied a signal from its Binance spot and perpetual markets. Both needed to move in the same direction, and the four alts needed to lag that move by more than the stressed trading cost. The signal used only bars completed five minutes or more before entry. Each block started with $136.80, with 5× maximum leverage, an 80% margin budget, $10 maximum planned risk per coin and a $30 daily loss limit. Funding transfers, historical order queues and synchronized order-book depth were not observed. [Frozen design](alt_anchor_protocol.md) · [Public contract terms](rotation_five_receipts.json)

| Result | March 16–29, 2026 | November 11–24, 2026 |
|---|---:|---:|
| Scheduled decision times | 1,008 | 1,008 |
| BTC spot and perpetual shock confirmed | 191 | 258 |
| Four-alt catch-up condition met | 38 | 33 |
| Alt basket within margin at prior marks | 38/38 | 33/33 |
| BTC/ETH/SOL/XRP within margin on the same signals | 13/38 | 33/33 |
| Median required margin and fee reserve, alt basket | $73.48 | $58.84 |
| Median required margin and fee reserve, BTC basket | $110.30 | $93.74 |
| Missing an active prior trade minute, independent opportunities | 35 | 31 |
| Fewer than three contracts at one or more entries after planning | 2 | 1 |
| Passed entry checks but exit unmeasurable | 1 | 0 |
| Complete independent four-coin baskets | 0 | 1 |
| Sequential modeled account net after fees and execution cost | Unknown | +$1.03717 |
| Sequential drawdown on completed basket closes | Unknown | $0.00 across one close |

On March 19 at 16:05 UTC, a long basket passed the entry checks. At exit the SOL minute had fewer than three reported contracts and DOGE lacked an active trade at the ten-minute deadline. The sequential account consequently suspended before the next 23 signals. Terminal P&L and drawdown are unknown. The independent opportunity count above continued examining every scheduled signal with a fresh starting balance.

On November 14 at 15:20 UTC, one short basket met the conditions. Gross price P&L was +$1.57050, estimated fees were $0.35355 and modeled execution cost was $0.17977. Net was +$1.03717, or +$0.77051 at 1.5× the combined costs. SOL contributed +$0.91034 to base net. Both the always-long and reversed control were long on this occasion and returned −$2.10383 each on the same trade candles. One modeled winner cannot establish the next trade's win probability. No exchange orders were submitted. [Per-leg observations and control results](alt_anchor_results.json)

The directional evidence across all signal times was weaker. Charging the identical base costs against the ten-minute change in Delta marks gave the following cumulative hypothetical results. These measurements use price references, ignore intrawindow protective exits and do not demonstrate tradability.

| Ten-minute costed mark comparison | March (38 signals) | November (33 signals) |
|---|---:|---:|
| Candidate net; positive signals | −$29.34 (9/38) | −$9.65 (8/33) |
| Always-long net; positive signals | −$39.84 (7/38) | −$9.00 (7/33) |
| Reversed net; positive signals | −$20.17 (12/38) | −$25.46 (5/33) |

DOGE most often lacked an active planning minute, at 29 of the 35 affected March signals and 28 of 31 in November. For XRP these counts were 24 and 13, for SOL 11 and 16, and for ETH 2 and 6. Multiple coins can be inactive at the same time. The isolated November winner and improved budget fit do not outweigh the sparse four-leg price evidence and negative reference-price result in both periods.

The two blocks do not overlap. Other studies had already examined these dates before this candidate was registered. The input capsule retains the selected market observations and source receipts from 252 Delta candle requests across the two blocks. Official Binance spot and futures archives were checksum-verified. November spot used official daily archives, including the warm-up date, because the monthly checksum was unavailable at collection. The independent checker reconstructs 2,016 decisions, 449 confirmations, 71 signals and 36 candidate/control leg outcomes including incomplete exits. [Observation capsule](alt_anchor_inputs.json.gz) · [Independent checker](alt_anchor_verify.py) · [Official Binance archive documentation](https://github.com/binance/binance-public-data) · [Delta candle documentation](https://docs.delta.exchange/#get-historical-ohlc-candles)
