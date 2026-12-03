# Did two consecutive moves that paid their costs keep going?

**The four-coin trend rule failed its historical qualification.** July lost money. August showed gains on a small number of settlements, but production’s after-cost gain of $4.29 became a $0.34 loss at stressed costs. The testnet account stopped after an unpriceable exit in both blocks, so its terminal P&L remains unknown.

The idea came from the [trade1.xlsx payoff analysis](payoff_frontier_readout.md). Of 31 recorded BTC, ETH, SOL and XRP baskets, seven won and only 16 could have won with the best hindsight directions at their original fixed endpoints. This test looked for evidence of enough movement *before* entry. At each decision, the signs set by the first ten-minute interval had to persist for every coin over the next ten-minute interval. Each interval independently had to cover commission and execution drag. Five minutes separated the last feature candle's close from entry. This differs from the [six-interval volatility test](vol_budget_protocol.md), which summed absolute movement without requiring a consistent sign or sufficient movement in each interval.

## Signals and data

| Production-derived gate on 1,080 clocks per block | July 16–30, 2026 | August 16–30, 2026 |
| --- | ---: | ---: |
| Missing lookback candles | 0 | 0 |
| At least one candle below three contracts | 11 | 7 |
| One or more coins flat or changed direction | 873 | 886 |
| First ten-minute move did not pay modeled costs | 136 | 97 |
| Second move did not pay modeled costs | 31 | 30 |
| Passed both moves and direction tests | 29 | 60 |

The two venues received identical signals. Although each coin could take its own direction, 88 of 89 selected baskets pointed all four coins the same way. The one mixed-direction opportunity was in August. These datasets were previously used for other strategy research.

## Running $136.80 account on each venue

| Venue and period | Positive / closed | Trading dates | Gross USD | Fees USD | Execution drag USD | Known net USD | Known stress net USD | Known closed drawdown USD |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Production, July | 5 / 21 | 7 | −2.79 | 11.91 | 6.05 | −20.75 | −29.73 | 21.02 |
| Production, August | 4 / 10 | 4 | +13.56 | 6.14 | 3.12 | +4.29 | −0.34 | 4.88 |
| Testnet, July, before suspension | 0 / 4 | 2 | −4.23 | 2.27 | 1.15 | −7.65 | −9.36 | 7.65 |
| Testnet, August, before suspension | 4 / 7 | 4 | +14.26 | 4.30 | 2.18 | +7.78 | +4.54 | 4.40 |

Production rejected eight July signals and 50 August signals at planning. In July, on 20 mutually settled production clocks, the candidate lost $22.27 against $12.99 lost by buying everything and $11.99 lost by reversing the signal. In August the candidate led buy-only $6.10 to $3.55 across nine shared clocks and led the reverse $7.74 to −$13.05 across five. In July testnet, one entry could not be priced before one admitted exit suspended the account. August testnet likewise had one admitted unresolved exit. None of the running accounts reached 30 settlements on ten trading dates.

## Standalone observations

Restarting cash and risk independently for each signal tests entry selection without compounding. July production settled all 29 (7 wins, −$27.50 net, −$39.90 stress), August settled 7 of 60 (4 wins, +$9.18, +$6.02 stress). July testnet settled 15 of 29 (zero wins, −$30.85, −$37.34 stress) and had five unobservable exits. August testnet settled 5 of 60 (2 wins, +$7.12, +$4.86 stress). These are independent model observations and cannot be added to the account ledger.

The [frozen rule](trend_room_protocol.md) names the [production archive](positioning_public_evidence.json.gz), [native testnet tape](round6-delta.json.gz) and prescribed risk model. The [main replay](trend_room.py) and [independent audit](trend_room_checks.py) run offline. The audit rebuilt 2,160 gate decisions, 24 chronological or standalone model/control paths and 1,244 settled or unknown leg outcomes; it also checked embargo, threshold, costs, drawdowns and matched controls. The [portable result](trend_room_results.json.gz) has SHA-256 `4a1091ceafc1c6e6041cc30a12d689973a9c360e8bc622d234b8dd71507eda44`. Historical five-minute traded candle volume establishes neither simultaneous three-contract availability nor actual fills; the venue tick conventions come from archived product metadata.

