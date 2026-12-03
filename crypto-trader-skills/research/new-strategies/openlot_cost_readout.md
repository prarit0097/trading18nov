# Which costs erased the historical ten-minute edge?

Across the 738 BTC/ETH opportunities priced on both Delta testnet and production, native demo prices imply **+$3.01 gross, −$150.11 net** using the original cost model. Model fees account for **$101.50** and the execution allowance for **$51.61**. Of the 362 opportunities that were positive before costs, 177 turned flat or negative after costs. 185 of 738 were winners after costs, **25.1%**.

| UTC period | Coin | Priced on both | Demo gross | Demo net | Reverse net | Always-long net |
|---|---|---:|---:|---:|---:|---:|
| November 12–18 | BTC | 191 | −$12.03 | −$79.82 | −$55.75 | −$83.12 |
| November 12–18 | ETH | 245 | +$7.37 | −$16.89 | −$31.63 | −$17.73 |
| November 28–December 2 | BTC | 149 | +$7.18 | −$40.30 | −$54.66 | −$58.53 |
| November 28–December 2 | ETH | 153 | +$0.49 | −$13.10 | −$14.08 | −$16.89 |

Each baseline uses the same coin, time, three-contract size and model costs. Reversing improves early BTC but still loses. The fixed-cost hurdle is roughly 17.8 bp round trip, or 26.7 bp under the 1.5× stress, before funding. These allowances do not measure realized spread or fills. The paired sample excludes 132 unavailable demo observations, of which 122 are ETH. Testnet ETH coverage fell from 245/302 to 153/218, so comparing only priced examples can misstate performance in thinner periods. Opportunities overlap across source strategies and cannot be treated as independent trades or combined into a financed P&L.

Next experiments should test whether entry criteria predict enough movement to clear costs, and account for quotes that are actually tradable at that time. Preserve the matched reverse and always-long comparisons and count missing clocks. These two source periods have already been analyzed and are development evidence.

[Reproducible output](openlot_cost_diagnostic.json) · [Independent arithmetic check](openlot_cost_diagnostic.py) · [Original census](openlot_census_readout.md)
