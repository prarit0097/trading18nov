# Transferring a BTC/ETH volatility-band strategy to four Delta markets

**Decision: keep the strategy out of the demo campaign.** It produced 36 historical signals, two baskets with enough active trade candles to model settlement, and two modeled losses. Across the 32 clocks covered by previously recorded native bid/ask tapes, it produced zero signals. Account orders placed by this research: zero.

### What the catalogue showed

Strategy 3874, Multi-Layer Volatility Band, was positive after modeled costs for BTC and ETH in both Binance 30-minute windows. These were catalogue selection results in USDT. Each market also had one unsettled position per period. The original source uses a 12-bar moving average and true-range bands. Its reported one-unit results depend on market, size, entry rule and holding time. The new Delta rule trades three contracts per coin and looks for four-coin price convergence within ten minutes. [BTC/ETH catalogue replay](../delta-pine-liquid-replay.json) · [Pinned original strategy](https://github.com/fmzquant/strategies/blob/7853bb2bf262c4567ac238d3552d97f0e50cb801/%E5%A4%9A%E5%B1%82%E6%B3%A2%E5%8A%A8%E5%B8%A6%E4%BA%A4%E6%98%93%E7%AD%96%E7%95%A5-Multi-Layer-Volatility-Band-Trading-Strategy.md)

| Original catalogue replay | BTC net wins / closed | BTC net USDT | ETH net wins / closed | ETH net USDT |
|---|---:|---:|---:|---:|
| September 23–October 20 IST | 13/17 | +6,337.06 | 7/15 | +46.50 |
| October 21–November 3 IST | 7/7 | +6,183.15 | 6/7 | +224.58 |

The rule buys the two coins furthest below their peers and sells the two furthest above, using deviations from each coin's own 30-minute average measured in units of its recent true range. A sufficiently large difference and a modeled gross move above basket costs are both required. The signal is calculated entirely from closed mark-price minutes with a one-minute embargo. Stops and targets use mark prices, and the settlement model charges 5.9 basis points of fees and 3 basis points of execution allowance on entry and exit. Earlier studies used these Delta dates for other rules, making this historical transfer exploratory. [Frozen specification](family_transfer_protocol.md)

### What happened on Delta India testnet

| Four-coin basket, USD | November 11–20 UTC | November 22–December 1 UTC |
|---|---:|---:|
| Decision clocks | 2,160 | 2,160 |
| Within band / projected move below costs | 2,127 / 19 | 2,114 / 24 |
| Signals | 14 | 22 |
| Missing active trade in prior minute | 13 | 15 |
| Planner rejected / overlap | 0 / 0 | 5 / 1 |
| Modeled baskets settled / net winners | 1 / 0 | 1 / 0 |
| Gross | +0.4545 | −27.6240 |
| Fees / execution allowance | 0.5634 / 0.2865 | 0.5632 / 0.2864 |
| Net / net with 1.5× costs | −0.3953 / −0.8202 | −28.4736 / −28.8984 |
| Always-long net at same entry | −3.0533 | −1.2656 |
| Reverse-sides net at same entry | −1.3043 | −1.2896 |

Across the two separate simulations, gross was −$27.1695, fees were $1.1266 and the execution allowance was $0.5728, giving **−$28.8689 combined**. Each block had a single realized loss, so its realized peak-to-trough USD drawdown equals its net loss magnitude. Capital resets between blocks. Funding boundaries were excluded. Thin testnet prints, absent historical displayed depth at the two settled clocks and the tiny sample prevent a reliable win-rate estimate. [Full event and control results](family_transfer_history.json)

On November 23 at 14:05 UTC the strategy shorted ETH in the model at an active trade-minute open of $1,819. At the ten-minute deadline, a 61-contract trade candle opened at $2,726.30 and closed at $1,842.30. The mark at that same deadline opened at $1,817.8968. No intervening mark crossed the registered stop or target. The resulting ETH leg loss was $27.3404 after costs against a planned $7.8498 for the whole basket. The candle contains no evidence of an executable three-contract offer at that price. This discrepancy explains most of the modeled loss and shows why a stop-based risk budget cannot guarantee an execution price. The outlying observation remains included. [Portable public price evidence](family_transfer_evidence.json.gz)

Across all 36 signals, gross price direction also failed to generate a profitable mark-to-mark strategy after costs. Candidate mark endpoints won 6/36 and summed to −$21.9589, against 9/36 and −$29.6668 always-long, and 4/36 and −$40.5298 mirrored. These independent per-signal endpoints omit entry admission and protective exits; overlapping endpoints do not form an account equity curve. [Historical endpoint results](family_transfer_history.json)

Four sealed public bid/ask archives from December 2–3 yielded 32 unique clocks with enough recording time until the deadline. Thirteen had a qualifying four-coin entry book, 15 had a qualifying deadline book, and nine had both. All 32 clocks stayed inside the band. Displayed depth had to cover three contracts on both sides of all four markets and pass the original receipt and freshness checks. This yields **zero quote-priced baskets** and no bid/ask win rate. [Native bid/ask audit](family_transfer_books.json)

### Verification and forward evidence

The portable public extract includes individually time-keyed half-hour high, low and close values, embargoed minute closes, and raw one-minute trade/mark observations around every signal. Independent arithmetic reproduces all 4,320 historical decision classifications, all 36 side assignments and three sets of endpoint calculations. It also checks all eight settled legs against candle admission, the absence of a mark touch, exit chronology and gross, fee, execution allowance, base and stressed P&L. Run `python family_transfer_checks.py` with the extract and historical JSON in the same directory. The public extract SHA-256 is `a11dea3bd1e2cd0b074cb4c6a79cb0becc4a5e8f3b5fb8f2995cea3a83fc2621`. [Verifier](family_transfer_checks.py) · [Supplementary source manifest](family_transfer_sources.json)

Two blind observations were registered before 03:20 and 03:35 UTC on December 3. Each requires a pre-clock public mark decision and reuses the separately registered public quote observer for endpoint receipts. Only signals known before their own clock can count. Keep their outcomes distinct from the historical totals. [Forward registration](family_transfer_forward_registration.json)

At the first clock the band rule declined entry 38.94 seconds before 03:20 UTC. The maximum absolute deviation from the cross-coin median was about 0.763 true ranges, below 2.03904. Projected gross convergence was $0.2980 against the $0.7937 cost threshold. The public four-coin entry book also failed its completeness test. This is a genuine prospective observation with zero eligible trades. [Forward results](family_transfer_forward_results.json) · [Public decision and book receipts](family_transfer_forward_evidence.json.gz)
