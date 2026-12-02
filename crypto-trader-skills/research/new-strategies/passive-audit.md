# Round 3 audit of passive entries and timed exits

All 248 settled modeled positions reconciled to the archived one-minute trade candles using independent decimal arithmetic. The archive contained 69 March positions and 179 April positions across the three separate rule accounts. February has no candle coverage. None of the three rules qualified. [Frozen protocol](round3-protocol.md) · [Replay results](round3.json)

## Source coverage

The saved compressed tape SHA-256 was `d450117d346c1c7945e7620958a59f7bcb00e285610c8cd6b1662f260f86128d`. The capture and frozen rule hashes matched the replay. Every stored bar had a unique minute-grid timestamp, valid OHLC ordering and nonnegative volume. Each period requested 21,600 test minutes per symbol, plus 1,440 preceding warm-up minutes.

| UTC test dates | BTC rows | ETH rows | SOL rows | XRP rows | Interpretation |
| --- | ---: | ---: | ---: | ---: | --- |
| February 1–15 | 0 | 0 | 0 | 0 | All warm-up and test minutes unavailable |
| March 1–15 | 4,028 | 4,028 | 4,024 | 4,020 | At most three partial or full dates, no prior-day warm-up |
| April 1–15 | 21,599 | 21,578 | 21,546 | 21,328 | Gaps plus 428, 2,708, 9,644 and 14,611 zero-volume rows respectively |

Independent public testnet API requests for BTC and SOL returned HTTP 200 and empty results for ten-minute slices starting February 8 and March 12 at 12:00 UTC. In the March 13 04:48–04:57 window the first returned BTC minute was 04:52 and the first SOL minute 04:54, matching the archive. Both returned ten rows for April 10 at 12:00 UTC. These samples verify published coverage at the selected times. They cannot establish why older rows were absent. Treat February as unavailable and March as partial. [Delta candle endpoint](https://docs.delta.exchange/#candlesticks)

## Matches to the registered execution convention

For every settled row the audit verified the five-minute decision grid, one-minute delay, hour-boundary veto, absence of overlapping same-symbol positions within a rule, strict passive-side opening, one-tick penetration and total minute volume of at least three contracts. It reconstructed the first allowed stop, target or deadline from the raw tape, including adverse gap prices, no improved target price and no favorable entry-minute target. All quantities, entry and exit prices, exit reasons, times, fees, exit-only execution drag and net P&L matched.

For example, the April 1 02:10 UTC BTC wick-offer decision posted a hypothetical sell at 68,019.5. The 02:11 bar opened at 64,972.2, reached 68,100 and recorded 667 contracts. It offers no chronology for its low relative to the assumed sale. The 02:12 bar ranged from 64,972.2 to 69,447, spanning both protective levels. Stop priority selected 68,699.7 and assigned the close of that bar, 02:13. Three contracts lost $2.040600 gross, $0.241993 in modeled fees and $0.061830 in exit drag, for −$2.344423 net. The volume-node rule separately proposed the same trade. Counting both rows would overstate independent evidence.

The first implementation could shift an exact stop or target by one tick during binary floating-point multiplication. The corrected implementation uses decimal arithmetic before rounding. Synthetic checks verified the 2,045.10 target on a 2,005.00 ETH buy with a 0.05 tick and the 1.1110 stop on a 1.1000 XRP short with a 0.0001 tick. Both the independent reconstruction and the regression suite ran on the corrected implementation. [Synthetic checks](passive_checks.py)

| Held-out April | Settled trades | Entry dates | Base net USD | Stressed net USD | Lower day-bootstrap mean USD | Unresolved exits |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Peer dip bid | 47 | 15 | −10.391635 | −15.214403 | −0.412613 | 3 |
| Wick supply offer | 24 | 5 | −17.664124 | −20.459286 | −0.949494 | 4 |
| Volume-node recoil | 108 | 8 | +2.979739 | −5.917592 | −0.205473 | 4 |

The April volume-node result came from ETH (+$11.0963, 71 closes), offset by BTC (−$6.6296, 34 closes) and SOL (−$1.4870, three closes). XRP had zero settled closes. Its stressed loss, negative lower bound, eight active dates and four unresolved exits independently preclude qualification. Under the registered risk policy an unresolved exit blocks its symbol and continues to reserve risk, so measured quote and close counts are censored. Risk reservation and four-symbol quote counts describe the replay's assumptions about capacity. Margin, four-way fills and any liquidations require separate evidence.

## Time held and requirements for a prospective simulator

The modeled deadline is ten minutes after the start of the fill minute. If a resting order filled at second 59 and the deadline minute's first trade occurred at second zero, elapsed time would be about nine minutes. The reverse timing can produce almost eleven minutes. Neither the exact holding time nor a systematic bias can be inferred from OHLCV. A first trade could be on the wrong side or too small for liquidation. One-tick penetration and total minute volume cannot identify aggressor, quantity at the crossed prices, the live spread or queue position. A favorable or adverse price can also have occurred before the proposed trade. The conservative adverse-first rule resolves ambiguity for scoring.

A prospective paper executor needs a timestamped post-only quote decision, a latency and acceptance model, continuously recorded bid/ask levels with sizes, and same-venue sequenced trades with side, price and size. Preserve expirations, partial fills, gaps and cancellations. Credit any trade-through using only qualifying volume after activation. Measure the deadline from the inferred fill event, with an explicit first-fill versus per-fill policy, then value the close from executable opposite-side depth after the applicable latency. Preserve unrealized exposure if depth runs out. Report these as modeled events. Actual demo verification requires exchange acknowledgments, fills, cancellation/protection records, margin, fees and signed funding. [Passive execution evidence](round2-audit.md)
