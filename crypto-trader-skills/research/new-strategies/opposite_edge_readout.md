# What happened after both sides of the earlier range broke?

Only one four-coin proposal passed the frozen cost gate across 1,008 scheduled clocks. At 13:20 UTC on November 25, the long production candle model earned **$0.62752 after costs** and **$0.24318 at 1.5× costs**. The always-long control had the identical entry and result, while the reverse lost $2.16488 after costs. The demo planning minute was inactive, so there was no demo price outcome or account order. July offered no cost-qualified proposal.

| UTC development period | Scheduled | Anchor history incomplete | Ordered breaks agree on both anchors | Other inputs missing after agreement | Four-coin proposals before cost gate | Pass cost gate | Modeled demo closes |
|---|---:|---:|---:|---:|---:|---:|---:|
| July 14–20 | 504 | 21 | 3 | 2 | 1 | 0 | 0 |
| Nov 25–Dec 1 | 504 | 21 | 4 | 0 | 4 | 1 | 0 |

The ordered signal requires BTC and ETH trade and mark bars each to break the two earlier boundaries in the same order, then close inside the range. A bar that breaches both edges is ambiguous. The last closed candle ends one minute before entry. The registered basket additionally needs room for costs on the expected move. The one passing proposal projected $1.94846 gross against $1.15347 in stressed expenses, but the modeled ten-minute result earned only $1.39620 gross. It paid $0.50957 in fees and $0.25911 in modeled execution drag.

Ignoring the room gate yields four modeled November production closes. Two won and their combined result was **−$2.33744**, or **−$3.93996 stressed**. Matched reverse and always-long lost $4.07264 and $3.85064 after costs. The sole ungated July proposal failed the production opening-volume check. Neither period supplied an ungated demo close. These are historical public-candle simulations with protected exit rules, three contracts per market and the existing margin/risk gates. The four streams are two assets on one venue and do not establish four independent confirmations.

The initial clipped packs preserved only planning, entry and exit windows, so all 1,008 signal windows initially lacked anchor inputs. The replay recovered 160 original production responses from the saved cache, verified the raw hashes and matched every previously published minute row to the same response. The dates, decision clocks, rule and execution archives stayed fixed. The first three scheduled clocks of each UTC date still lack part of the feature window due to the clipped original daily request boundaries. A missing clock does not count as a no-signal observation. The portable output records all source hashes, exact offers, charges and modeled executions. Reproducing the feature locally also needs the original public cache on the F drive.

An independent rational-arithmetic replay checked 227,517 original rows, every scheduled decision, the five complete offers, and the four priced exits for the registered production candidate. The corresponding demo SOL planning minute recorded zero volume.

[Frozen design](opposite_edge_protocol.md) · [Original clipped coverage attempt](opposite_edge_clipped_coverage.json.gz) · [Verified replay](opposite_edge.py) · [Results](opposite_edge_results.json.gz)
