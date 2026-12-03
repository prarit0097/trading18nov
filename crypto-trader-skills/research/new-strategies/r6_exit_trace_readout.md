# Can the nine missing R6 basket exits be recovered?

**No additional basket could be priced.** On the original 62 fixed offers, 14 stand-alone four-leg baskets still have a modeled net result. Four of those 14 were winners, and their combined result was −$12.415891422. Nine other baskets lack one or two exits. The known components of an incomplete basket cannot be added to those 14 as though the basket had closed.

## Exact deadlines on Delta India testnet

The 10 missing legs are all ten-minute timeout exits. There were three contracts per leg. The table gives USD after modeled fees and execution costs on the 26 legs with prices. Each last-column figure is an algebraic bound conditional on the unresolved contracts all closing at some nonnegative price at that time. Numbers in the last column are rounded **outward** to cents. Every interval permits both a positive and a negative outcome.

| November 2026 date | Entry UTC | Exit due UTC | Missing three-contract legs | Known leg net, USD | Conditional basket bound, USD |
|---|---|---|---|---:|---:|
| 19 | 15:15 | 15:25 | SOL long, XRP long | −1.1306 | ≥ −231.78 |
| 20 | 15:15 | 15:25 | XRP short | +5.8274 | ≤ +8.61 |
| 20 | 15:30 | 15:40 | XRP short | −0.9160 | ≤ +1.83 |
| 20 | 15:45 | 15:55 | XRP short | −0.2228 | ≤ +2.51 |
| 22 | 08:45 | 08:55 | SOL short | −0.3120 | ≤ +211.53 |
| 24 | 15:25 | 15:35 | XRP short | −2.0385 | ≤ +0.70 |
| 24 | 15:30 | 15:40 | SOL short | −0.4675 | ≤ +207.35 |
| 24 | 15:45 | 15:55 | XRP long | −0.4292 | ≥ −3.18 |
| 26 | 15:40 | 15:50 | XRP long | +0.0876 | ≥ −2.75 |

## What the market records establish

- **One-minute trade data.** For nine legs the archived wide query returned a carried candle with zero contracts, and a second query for the exact UTC minute returned an empty list. For SOL on Nov 24 at 15:40, both queries returned one contract at $69.461. The price for the other two contracts is unknown. The original model requires at least three contracts of volume in that minute.
- **Five-second trade data.** The native endpoint rejected five-second bars for SOL and XRP at all ten deadlines. Its historical BTC control on Nov 23 at 14:05 UTC returned all 12 successive five-second bars, each with at least three contracts. BTC cannot price an exit in an altcoin.
- **Public trade prints.** Each of the ten dated requests to the native symbol trades endpoint returned 50 Dec 3 prints. None matched its historical minute. Separate recent SOL and XRP controls also returned 50 prints each. The official REST reference describes a recent-trades feed. [Delta public trades](https://docs.delta.exchange/#get-public-trades)
- **Trade Data downloads.** The Delta Demo frontend offers a trade-data dashboard. Its native testnet futures filter and Nov 2026 SOLUSD/XRPUSD daily file lists each returned HTTP 401 to public reads. The dashboard labels its partitions India and Global. No file for these minutes with verified testnet provenance was obtained. The available account connector exposes recent public trades and account-specific fill exports, with no matching market-archive operation. [Delta Demo Trade Data](https://demo.delta.exchange/app/trade_history)
- **Price bounds.** The legacy modeled fee and execution drag total 0.00089 times traded value per side. At unknown exit price x, a missing leg contributes q × [s × (x − entry) − 0.00089 × (entry + x)], where q is the quantity and s is +1 for long or −1 for short. Both sides of each interval cannot be bounded by evidence. A planned stop does not provide an observed execution price.

## Reproduction

The [frozen protocol](r6_exit_trace_protocol.md), [market receipts](r6_exit_trace_market.json.gz), [archive access receipts](r6_exit_trace_archive.json), and [per-basket results](r6_exit_trace_results.json) preserve the queries, response digests, size checks and full-precision bounds. Run `python r6_exit_trace.py` and `python r6_exit_trace_checks.py` from this directory to verify locally without network access. No orders were submitted.
