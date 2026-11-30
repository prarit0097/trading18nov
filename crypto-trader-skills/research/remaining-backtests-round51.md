# Remaining BTC and ETH backtests, round 51

Three entries received verified historical scopes. The original 785-entry backlog now contains 339 tested entries, 281 documented exclusions and 165 pending entries. The workbook adds five result rows and reaches 5,691 tested catalogue entries.

## Verified results

| ID and scope | Closed lots | Gross P&L | P&L after modeled fees | Max closed-equity drawdown |
| --- | ---: | ---: | ---: | ---: |
| #929 BTC-heavy initial inventory | 1 | +0.539586 USDT | −2.250384027 USDT | 2.250384027 USDT |
| #929 BTC-light initial inventory | 1 | +0.1488659 USDT | −0.811958579 USDT | 0.811958579 USDT |
| #929 approximately balanced initial inventory | 0 | 0 USDT | 0 USDT | 0 USDT |
| #4438 dated BTC inverse quarterly future | 3 | +0.0000716915 BTC | +0.0000679616 BTC | 0.0000060553 BTC |
| #5196 selected ETH inverse perpetual window | 0 | 0 ETH | 0 ETH | 0 ETH |

- **#929.** The original Shannon rebalance code ran three seeded allocation cases on the same Binance BTCUSDT historical spot day. Two isolated runs match. The independent verifier rechecked 7,393 source decisions, including second depth levels and causal RSI from the recorded prints. With the selected 0.1% per-side modeled fee, both completed sell reductions lost money. The positive marked balance changes include remaining BTC holdings. Historical print volume supports the modeled maker fills. [Strategy evidence](fmz-native-round56-929-shannon.json)
- **#4438.** The offline replay uses the original BTC Bollinger conditions and selected quarterly setting on OKX BTC-USD-260925, with 0.1 BTC starting collateral, 10x and a UTC+8 strategy clock. Python 2 exception, print and dictionary-iteration semantics were migrated, and the legacy BTC symbol lookup was mapped to the same native BTC/USD instrument. The chosen 21-day period starts on 3 September local time and ends before expiration. Independently reconciled archives contain 31,801 minutes and 167,735 trades for the staged interval. Across 83 six-hour aggregates the first 39 warm the strategy. Two repeat runs reach identical triggers, fills and terminal wallet values. Both wins and the loss reconcile to BTC settlement. The maker/taker rates are modeled at 0.02% and 0.05%. Every fill matches a traded minute within one venue tick. The report records simulated quote behavior. [Strategy evidence](fmz-native-round51-4438-bollinger-quarter.json) · [OKX expiry specifications](https://www.okx.com/en-us/help/expiry-futures)
- **#5196.** The native replay of the original ETH inverse grid fills five one-contract maker bids and leaves one order resting. The saved metadata uses identical start and end times, so the study selects 00:00–07:00 UTC on that saved date. Simulated cash, open maker fees, margin and reserved funds independently reconcile. The marked gain of +0.00753850 ETH includes the open exposure. Closed-lot win rate is undefined. [Strategy evidence](fmz-native-round51-5196-inverse-grid.json)

## Additional evidence

- **#4774.** The last published candle matches the exact four-hour partial aggregate from independent one- and fifteen-minute Binance archives and confirms the UTC+8 cutoff. The publisher screenshot shows actual short exposure. Its active short setting and zero-quantity rule remain unverified. [Publisher evidence](fmz-round51-4774-publisher-evidence.json)
- **#5092.** The original financed, zero-fee OKCoin BTC/CNY setup requires synchronized depth and trade prints. The published FMZ routes and examined historical collections supplied no usable matching tape. [Data dependency](fmz-native-round57-5092-author-scope.md)
- **#5773.** The extended 20-minute recorded BTC and ETH perpetual scopes reconcile three opening fills, all eight cancellations and 42 portfolio marks. The opposite ETH buy never filled. The supplemental replay contains zero closed positions and supplies no extra workbook result or disposition. [Post-fill evidence](fmz-native-round58-5773-postfill.json)

Delta Demo entries remain on hold. The repository suite passed 342 tests and 89 subtests. Workbook verification compared every prior performance row, all 168 reviewed coverage addresses and the updated range.
