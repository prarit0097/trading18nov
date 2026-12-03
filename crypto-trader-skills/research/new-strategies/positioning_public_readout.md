# Did the two positive testnet blocks survive production prices?

**The full divergence strategy lost money after modeled costs in both periods.** The original rule and signal times were frozen before retrieving production outcomes. July's $0.04 testnet gain became a $18.92 loss on the complete production simulation. August's $5.35 gain became a $1.08 loss. These are historical, conditional four-coin baskets. [Original testnet comparison](round6-report.md) · [Frozen signals](positioning_public_registration.json)

| Metric, USD where applicable | July 16–30 | August 16–30 |
|---|---:|---:|
| Original proposals | 29 | 237 |
| Production baskets settled / entry dates | 23 / 8 | 12 / 3 |
| Winners / win rate | 2 / 8.7% | 4 / 33.3% |
| Gross | +0.6624 | +9.9663 |
| Modeled fees | 12.9834 | 7.3204 |
| Modeled execution drag | 6.6017 | 3.7222 |
| **Net** | **−18.9228** | **−1.0763** |
| Net at 1.5× costs | −28.7154 | −6.5976 |
| Maximum closed-equity drawdown | 18.9228 | 9.3381 |
| Planning vetoes / overlapping positions | 5 / 1 | 220 / 5 |
| Unresolved entries / exits | 0 / 0 | 0 / 0 |

**What changed on the same trades?** For the exact 13 July baskets settled on testnet, production prices returned **−$11.4058** versus **+$0.0410** on testnet. August's original seven returned **+$5.2278** on production versus **+$5.3483** on testnet. The additional five feasible August baskets lost **$6.3040**, changing the sign for the complete production path. Reporting only the seven originally settled baskets would conceal that loss. [All decisions and paired outcomes](positioning_public_results.json)

| Same proposal times, independently funded controls | July net / closes | August net / closes |
|---|---:|---:|
| Reverse each proposed direction | −18.1021 / 22 | −10.6724 / 4 |
| Always long all four assets | −17.5686 / 24 | +1.7582 / 17 |

The controls qualify for different trades as realized cash and subsequent sizing capacity diverge. Among baskets actually settled in both arms, divergence versus always-long was **−$16.9577 versus −$16.8209** over 20 July baskets, and **−$1.0763 versus +$7.0647** over 12 August baskets. The original production candidate failed the pre-existing minimum trade count, minimum dates, base and stressed profitability criteria in both blocks.

**Price and instrument coverage.** All four products supplied 4,344 of 4,344 expected production five-minute candles per period, including the two-hour planning warmup. Their contract multipliers matched the original specifications. BTCUSD's catalogued production tick is $0.50 versus the frozen testnet $0.10. The first run stopped at that check before computing P&L. A separately pinned comparison used current production ticks for rounding; both candidate net results and trade counts were identical. Every observed BTC OHLC value lay on the $0.50 grid. Historical tick rules, contemporaneous quote depth and actual fills were unavailable. [Price-grid note](positioning_public_tick_note.md) · [Production data and product responses](positioning_public_evidence.json.gz) · [Public Delta API](https://docs.delta.exchange/)

**Verification.** Run `python -B positioning_public.py` and `python -B positioning_public_verify.py` from this directory for offline reproduction. The independent check recalculates prices, stops, targets, adverse-first priority, quantities, fees, drag, net, stress and drawdown from the candle archive across 816 modeled leg observations, including the tick sensitivity. Source-signal reconstruction is available with `python -B positioning_public_register.py` when the original Binance archive is present. The candidate was selected because its testnet results were positive in these two periods. This comparison measures venue sensitivity and provides no untouched forward evidence. [Frozen protocol](positioning_public_protocol.md)
