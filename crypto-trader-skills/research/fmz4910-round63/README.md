# FMZ #4910 dated ETH inverse quarterly replay

The unchanged FMZ source and published parameters ran on OKX `ETH-USD-260925` from 12:55 UTC on September 10, 2026 to 16:30 UTC September 11. It starts with a modeled 1.6 ETH isolated hedge wallet at the source-defined 5× leverage. The bearish short entry regime at 13:00 on September 10 and bullish reversal at 14:00 the next day both occur under UTC and UTC+8 daily boundaries. The primary scope uses UTC+8. [Original strategy](https://www.fmz.com/strategy/171038), [OKX historical venue archives](https://www.okx.com/historical-data)

| API delay and daily phase | Closed short size | Closed gross ETH | Closed net ETH | Marked net ETH | Marked net drawdown ETH |
|---|---:|---:|---:|---:|---:|
| 100 ms, UTC+8 | 478 contracts | −0.16100830 | −0.16190147 | −0.19447359 | 0.21213676 |
| 50 ms, UTC+8 | 478 contracts | −0.16241084 | −0.16316782 | −0.20802393 | 0.22963631 |
| 200 ms, UTC+8 | 696 contracts | −0.23148527 | −0.23337968 | −0.27688099 | 0.29598533 |
| 100 ms, UTC | 478 contracts | −0.16019162 | −0.16147073 | −0.21328394 | 0.23679466 |

Every row closes one short position. Each leaves a long position open at cutoff. The primary long is 334 contracts. The 10 USD face-value inverse ledger uses the actual matched order prices and integer quantities. Fees are 2 bps maker and 5 bps taker. The workbook uses the closed-position P&L curve. Marked results use the public book midpoint and include open exposure. [OKX inverse expiry P&L](https://www.okx.com/en-gb/help/expiry-futures-pnl-calculation-rules)

The order book uses exact official daily archives by instrument. The independent Tardis capture matches all 15,685 overlapping Sep 1 timestamps in both natural BBO labels, prices and quantities. The active Sep 10 and 11 official books supply the exact displayed depth. Five high-volume crossing clocks use the complete available ladders from those same archives, with no data after each submission included. Resting entries draw from later signed trades strictly through the order, bounded by observed volume. Venue hedge-mode reduce-only rules reduce lower-priority excess closing orders while the source itself makes zero cancellations. [OKX reduce-only hedge rule](https://www.okx.com/en-ae/help/supplementary-information-for-the-upgrade-on-closing-and-tp-sl-orders-for), [Tardis OKX Futures data](https://docs.tardis.dev/historical-data-details/okex-futures)

September 25 delivery lies outside the window. The modeled isolated wallet also avoids cross-only daily settlement at 08:00 UTC. The margin audit stresses each observed midpoint by ±5% and uses an assumed maintenance requirement up to 5% of notional. It is a model sensitivity bound because the exact archived venue mark and a historical private account tier were unavailable. The ETH-USD-210326 first-of-month trade tape was reachable, while its required continuous same-contract daily warm candles were unavailable from the tested public sources. [OKX daily settlement scope](https://www.okx.com/en-us/help/expiry-futures-daily-settlement-mechanism), [OKX expiry specifications](https://www.okx.com/en-us/help/expiry-futures)

`scan4910.py` reconstructs the dated regime calendar. `stage4910.py` authenticates the strategy, confirms the 1-minute candle timeline against signed trades and reconstructs the top levels. `extend4910.py` recovers the full ladder at exact triggering order clocks. The audited inverse ledger, workbook companion and replay metadata are in the adjacent JSON reports.
