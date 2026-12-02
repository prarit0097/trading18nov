# Independent audit of the Delta trade and mark replay

All 90 settled simulated trades and all nine sets of signal and coverage counters reconciled to the saved candles. The locked July 1–15, 2026 block contained seven settled trades and two unresolved exits. None of the three rules met the registered sample and economic requirements. The positive July basis result rests on one XRP trade and omits an unresolved SOL position. [Frozen protocol](round2-protocol.md) · [Saved replay](round2.json)

## Signal timing and checks

The compressed input SHA-256 was `b3cf299b0270ed5f9502f1841286669a1062009a10f51fc0b06d2192dab72bc5`. The three signal source hashes matched the replay receipt. An independent traversal invoked those frozen signal functions and reconstructed scheduling, eligibility, bracket crossings, deadlines and costs without importing the replay engine. It matched every saved entry, side, price, exit time and reason. Decimal arithmetic reproduced the gross P&L, commissions, execution drag, winner counts and cumulative closed-trade drawdowns.

For each decision at time t, the final input candle started at t minus five minutes and ended at t. The audit required the traded candles and marks for both instruments at every five-minute timestamp of the lookback. BTC and ETH were mutual peers, as were SOL and XRP. All three rules received this same coverage check, including the basis rule which only reads the traded symbol and its mark. The eligible decision times fell at minutes 05 through 45 of each UTC hour. This kept the modeled holding interval away from the hour boundary. No position overlapped another position on the same symbol within a rule. No $10 trade-risk or $30 daily-loss veto occurred. Signal inputs exclude entry and exit bars. Availability of a positive-volume entry bar and the first recorded price in it are evaluated retrospectively.

## Locked July trades

The entry and deadline prices below are the opening prints of their five-minute trade candles. Every settled July trade exited on the ten-minute deadline under this convention. Each price is in USD per coin, and net P&L includes round-trip modeled fees and execution drag.

| Rule | Entry UTC | Instrument | Side | Entry | Exit | Net USD |
| --- | --- | --- | --- | ---: | ---: | ---: |
| Absorption | July 4 01:10 | SOL | Short | 81.9800 | 82.0700 | −0.708014 |
| Absorption | July 5 09:05 | XRP | Short | 1.1400 | 1.1380 | −0.000082 |
| Absorption | July 7 08:05 | XRP | Short | 1.1270 | 1.1260 | −0.003016 |
| Basis convergence | July 7 14:45 | XRP | Long | 1.1150 | 1.1240 | +0.021022 |
| Mark lead | July 4 00:10 | SOL | Long | 82.5000 | 82.6489 | +0.005752 |
| Mark lead | July 8 07:45 | BTC | Short | 62,797.5000 | 62,861.5000 | −0.527510 |
| Mark lead | July 12 05:25 | SOL | Short | 76.7021 | 76.7021 | −0.409589 |

| July rule | Resolved / triggered | Gross USD | Fees USD | Drag USD | Net USD | Stressed net USD | Closed drawdown USD |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Absorption | 3 / 4 | −0.261000 | 0.298388 | 0.151723 | −0.711111 | −0.936167 | 0.711111 |
| Basis convergence | 1 / 2 | +0.027000 | 0.003963 | 0.002015 | +0.021022 | +0.018033 | 0.000000 |
| Mark lead | 3 / 3 | +0.254700 | 0.786255 | 0.399791 | −0.931346 | −1.524369 | 0.937099 |

## Coverage and execution limits

Each 15-day block had 4,320 expected timestamps per series. All four mark series were complete in all three blocks, including the one-day warm-ups. The marks carried null volume. Every stored series had unique, ordered, five-minute-grid timestamps and internally consistent, positive finite OHLC values. The following counts cover the test dates. In addition, four SOL warm-up bars were missing in May and five XRP warm-up bars in June.

| Month | Missing BTC / ETH / SOL / XRP trade bars | Zero-volume BTC / ETH / SOL / XRP trade bars |
| --- | --- | --- |
| May | 1 / 0 / 1 / 5 | 21 / 42 / 430 / 1,203 |
| June | 0 / 0 / 2 / 18 | 9 / 32 / 681 / 924 |
| July | 0 / 0 / 0 / 16 | 9 / 30 / 486 / 1,194 |

The July 4 12:45 UTC SOL absorption entry and July 5 12:40 UTC SOL basis entry both had observed trade bars. Neither touched the modeled bracket, and both deadline bars had zero volume. The engine withheld their P&L and stopped assessing further SOL signals for that rule through the end of July 15. This removed 2,475 and 2,260 subsequent SOL decision times within eligible hours, respectively. The same mechanism removed 465 XRP slots for May absorption, 1,102 XRP slots for May mark lead and 3,201 SOL slots for June mark lead. Signal frequency and closed-trade drawdown are conditional on this censoring. Missing exits leave the eventual liquidation value unknown.

Five-minute timestamps place the first trade somewhere within its candle. Data publication delay, order arrival relative to that print, bid/ask spread, executable size and intrabar price order are unavailable. Three May trades, one per rule, touched both stop and target within a candle. The adverse-first convention assigned the stop. July had zero dual touches. A candle reaching a stop establishes a price range, while an actual closing order can slip or fill partially. The model applies a fixed cost per side. It has no dated account margin, maintenance-margin, leverage, liquidation or fill ledger. Its realized drawdown omits intratrade marks and unresolved positions. Hour filtering avoids scheduled boundary exposure under modeled timing. Funding debits, exact holding periods and realized account P&L require reconciliation to actual fills and cash flows.

## Evidence needed for a passive-order experiment

A separate test could post one small, fixed-price passive quote at a predeclared level and measure the value of spread capture after adverse selection, fees and the cost of exiting. Passive quoting is an established order family. This would test a different execution hypothesis from the three directional candle rules above.

1. Freeze the contract, side-selection rule, tick-rounded limit, size, quote lifetime, latency allowance, exit rule and costs before observing outcomes. Archive the same testnet product's timestamped REST L2 bid and ask prices and sizes, request/receive times, tick and contract units. Verify that the proposed quote would remain passive at modeled arrival using a fresh book. Delta documents price levels and public trades separately. [L2 order book](https://docs.delta.exchange/#get-l2-orderbook) · [Public trades](https://docs.delta.exchange/#get-public-trades)
2. Capture continuous same-venue public trades with aggressor side, exchange timestamp, price and size. A conservative historical proxy requires sells strictly below a resting buy price, or buys strictly above a resting sell price, after eligibility and before expiry. Bound credited quantity by witnessed through-volume and the proposed order size. Ambiguous ordering, stale books, gaps or unknown coverage leave the outcome unresolved. Preserve no-fill and partial-fill cases. REST returns recent trades, so widely spaced polls can lose events. A contemporaneous sequenced book feed can expose gaps and improve reconstruction. [Public trades](https://docs.delta.exchange/#get-public-trades) · [Delta WebSocket feeds](https://docs.delta.exchange/#websocket-feed)
3. Displayed size and same-price prints cannot establish queue position. Even a strict trade-through remains a counterfactual under assumptions about order acceptance, matching priority and the effect of inserting the quote. For exits, save contemporaneous opposite-side depth sufficient for the remaining quantity and model the price at each consumed level. Score all eligible quotes, fill rate, time to fill, partial fills, adverse price change, fees, exit costs and net P&L. A demo-account claim requires order acceptance/cancel timestamps, individual fills, charged fees and signed funding for the relevant order. [User fill history](https://docs.delta.exchange/#get-user-fills-by-filters)
