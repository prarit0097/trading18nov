# R6 positioning and the pre-entry volatility filter

**Keep the existing R6 rule.** The filter accepted 262 of 266 original signals (98.5%). It removed four clocks, changed one production settlement, and left the testnet settlements unchanged. Production lost money in both periods. Neither selected period met the original minimum of 30 closed baskets over 10 trading dates on either venue.

## Independent running accounts

The filter selected 27 of 29 July signals and 235 of 237 August signals. All 266 had complete qualifying production volume histories for measuring the pre-entry feature. Of those clocks, 181 fell outside the :05, :20 and :35 minute schedule used by the earlier standalone volatility study. Each account below started with $136.80 and three contracts on each of BTC, ETH, SOL and XRP.

| Venue and 2026 UTC dates | Filtered wins / closes | Trading dates | Original net USD | Filtered gross USD | Fees + drag USD | Filtered net USD | Filtered stress net USD | Closed-basket drawdown USD |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Production, July 16–30 | 2 / 23 | 8 | −18.92 | +0.29 | 12.99 + 6.60 | −19.30 | −29.09 | 19.30 |
| Production, Aug 16–30 | 4 / 12 | 3 | −1.08 | +9.97 | 7.32 + 3.72 | −1.08 | −6.60 | 9.34 |
| Testnet, July 16–30 | 4 / 13 | 6 | +0.04 | +11.20 | 7.40 + 3.76 | +0.04 | −5.54 | 6.86 |
| Testnet, Aug 16–30 | 3 / 7 | 2 | +5.35 | +11.82 | 4.29 + 2.18 | +5.35 | +2.11 | 2.49 |

Both testnet paths suspended at their first unpriceable admitted exit in each period. The testnet dollar figures and drawdowns describe the settled portions only. Terminal net P&L is unknown. In filtered July testnet six other entries were unobservable. On production, the complete filtered July and August terminal P&Ls were −$19.30 and −$1.08. Model prices use the original R6 five-minute traded-candle bracket assumptions and positive volume, which do not establish actual fills or displayed three-lot depth.

## What the filter changed

On production in July, 22 common settlements earned an identical −$17.93 in both accounts. Removing two signal times changed subsequent availability: an original-only basket lost $1.00 while a filtered-only basket lost $1.37. The filtered account finished $0.38 worse. August production and both testnet blocks had exactly the same settled clocks and results before and after filtering.

On matched July and August production settlements, buying all four coins did better than filtered R6 (July −$13.24 against −$17.33 across 20 clocks, August +$7.06 against −$1.08 across 12). Reversing R6 did better in July (−$17.42 against −$18.29 across 21) and worse in August (−$10.67 against +$7.07 on only four common clocks). The matched samples differ because each control has its own running cash, margin and exposure.

## Evidence

The [protocol](positioning_vol_protocol.md) was frozen before combining the two published historical studies. Inputs were the [266 original clocks and directions](positioning_public_registration.json), [native testnet candles](round6-delta.json.gz), [public production candles](positioning_public_evidence.json.gz), and the [prior volatility gate](vol_budget_protocol.md). Every feature uses only 13 consecutive fully elapsed production five-minute intervals ending at the decision time. Historical exchange publication latency is unknown. Both venues use the original R6 product and tick convention for comparison with the published baseline, including the separately documented [BTC tick difference](positioning_public_tick_note.md).

The [replay](positioning_vol.py) reproduced the original published production events and testnet settlements and metrics before comparison. The [independent audit](positioning_vol_verify.py) reconstructed all 266 gate decisions, 16 model account paths and 844 leg outcomes or missing outcomes, including cash, fees, stress costs, drawdown, suspension and matched controls. The [compressed results](positioning_vol_results.json.gz) have SHA-256 `24183a1e805420e2f22c43a74926827c881f3096eb2886d555f4b6a0a5c02c34`. Both scripts run offline using the existing published inputs.

