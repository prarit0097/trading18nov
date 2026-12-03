# How often could direction alone clear stressed costs?

The 15-source census recorded 870 opportunities. Deduplication by market and minute leaves **678 distinct market clocks**. Different strategies voted both ways at 58 of those clocks. Delta demo and production both had usable three-contract minute endpoints at 573 clocks. This diagnostic asks whether a trader given the future direction in advance could have cleared the same modeled fees and execution costs. It uses no strategy forecasts.

| UTC period | Coin | Priced on both | Demo above stress | Production above stress | Same direction and above stress on both | Demo missing |
|---|---|---:|---:|---:|---:|---:|
| November 12–18 | BTC | 154 | 42 | 44 | 39 | 2 |
| November 12–18 | ETH | 191 | 73 | 75 | 66 | 45 |
| November 28–December 2 | BTC | 112 | 26 | 22 | 17 | 7 |
| November 28–December 2 | ETH | 116 | 23 | 18 | 16 | 51 |
| Total | | 573 | 164 | 159 | 138 | 105 |

Even with the direction given in advance, only **164/573 (28.6%)** of the matched demo endpoints could clear the original 1.5× costs (5.9 bp fees and 3 bp execution allowance per side before stress). Only **138/573 (24.1%)** also cleared the hurdle on production with the same profitable direction. Production coverage of the dates that were missing on demo is retained in the machine-readable result. This conditional sample is not a count of independent trades. The model uses exact open-to-open ten-minute endpoints and excludes intrawindow bracket fills, funding and order queue effects.

Candidate validation should measure whether timestamp-observable inputs improve identification of moves large enough to pay costs, then compare direction on eligible clocks against fixed baselines. A directional hit rate alone would miss the main constraint in these data. A separate check used the original stored entry and exit prices and exact rational cross-multiplication to reproduce all four groups and denominators.

[Source census](openlot_census_readout.md) · [Deduplicated results](census_clock_room.json) · [Reproducible calculation](census_clock_room.py)
