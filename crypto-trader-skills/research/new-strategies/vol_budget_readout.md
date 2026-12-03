# Can recent volatility identify ten-minute opportunities?

**Yes for finding larger moves in these two periods. The test did not establish a profitable direction to trade.** Before each decision, the four-coin filter compared the dollar movement in the last six completed ten-minute intervals with their modeled trading costs. In both periods, the chance that *some* direction could have covered costs was higher among selected clocks. Even the best direction chosen in hindsight had negative average net room under the 1.5× cost assumption in both selected cohorts.

### Opportunity conditional on the pre-entry filter

The July 16–30 and August 16–30, 2026 UTC samples each contain 1,080 fixed clocks. Prices are Delta India production perpetual traded five-minute candle opens. Each hypothetical leg uses three contracts in BTC, ETH, SOL and XRP. The ten-minute fixed exit does not overlap the following decision. Budget per side is 5.9 bp fees plus 3 bp execution allowance, applied to observed notional. Net USD is the sum across the four legs. A positive hindsight basket means at least one of 16 long/short combinations cleared the budget.

| UTC period and gate | Positive hindsight baskets / priceable | Positive at 1.5× costs | Mean net per basket | Mean net at 1.5× |
|---|---:|---:|---:|---:|
| July, selected | 57/148 (38.51%) | 28/148 | +$0.0072 | −$0.4192 |
| July, rejected | 125/896 (13.95%) | 42/896 | −$0.3707 | −$0.7988 |
| August, selected | 225/428 (52.57%) | 146/428 | +$0.4312 | −$0.0978 |
| August, rejected | 132/634 (20.82%) | 71/634 | −$0.2665 | −$0.7632 |

In July, 30 clocks lacked eligible history. Endpoint evidence was complete for all 148 selected clocks and 896 of 902 rejected clocks. August had 16 unknown histories, with endpoints for all 428 selected clocks and 634 of 636 rejected clocks. A three-contract minimum applies to the total traded during each source candle; volume at the opening price is unknown.

The gate retained 57 of 182 positive observable hindsight outcomes in July (31.3%) and 225 of 357 in August (63.0%). Comparing within UTC days that contained both groups, selected clocks had a higher positive fraction on 10 of 13 days in July and 10 of 14 in August. Equal-weighted daily differences averaged +17.57 and +10.02 percentage points. Dates without both groups were unavailable for this paired comparison. As a supplementary concentration check, dropping the best selected day takes total July hindsight room from +$1.07 to −$3.21. August falls from +$184.54 to +$128.34.

### Trade direction still matters

| Selected sample and direction rule | July after-cost wins | July total net | August after-cost wins | August total net |
|---|---:|---:|---:|---:|
| Each coin follows its most recent completed ten-minute move | 21/144 | −$131.91 | 100/420 | −$326.43 |
| All four always long | 32/148 | −$117.65 | 118/428 | −$390.52 |
| Best common direction chosen after seeing prices | 57/148 | −$3.34 | 213/428 | +$154.76 |
| Best of all 16 directions chosen after seeing prices | 57/148 | +$1.07 | 225/428 | +$184.54 |

The prior-move rule abstained at four selected July clocks and eight selected August clocks because at least one coin had a flat prior move. The final two rows use future prices to bound directional opportunity. They describe exactly-timed candle endpoints under the specified cost model. Actual quotes, fills, price available for three contracts, portfolio margin and stop outcomes were not observed. These totals sum independent hypothetical baskets with no account admission or compounding.

**Research decision.** Keep this frozen gate as a comparison when testing an independently specified directional signal. Require a fresh period, matched ungated controls and executable price evidence before considering a pilot. The two causal direction rules examined here both lost money in both periods.

The offline replay and an independent integer-arithmetic checker reproduced every gate, all 16 endpoint direction choices, positive counts and stress counts across all 2,160 clocks. The existing archive includes the public response URLs, raw replies and hashes. [Frozen rules](vol_budget_protocol.md) · [Market evidence](positioning_public_evidence.json.gz) · [Full numeric results](vol_budget_results.json) · [Replay](vol_budget.py) · [Independent verification](vol_budget_check.py)
