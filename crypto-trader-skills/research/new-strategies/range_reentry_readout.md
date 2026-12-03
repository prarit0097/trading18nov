# Failed range breaks did not pay for the four-coin trade

The fixed rule selected 22 of 2,160 scheduled clocks. **Zero portfolios passed the production margin check or had testnet planning prices.** Independently examining the 22 matched production entry/deadline price pairs without the capital gate yielded six positive outcomes after base costs. Their total was **−$30.22 base and −$49.04 stressed**. These price differences do not represent funded baskets or exchange fills.

The rule required BTC and ETH trade and mark prices to break an older range on one side and then close back inside it. It forecast a return toward the more conservative old midpoint on each of four coins. It accepted only if all four directions had room and the combined estimate cleared stressed costs. The September and November 2025 dates were already used by other project research. Parameters, cost gate and exact decision clocks were set before this test. [Original protocol](range_reentry_protocol.md)

| Production comparison on registered UTC clocks | September 1–15 | November 1–15 |
|---|---:|---:|
| Scheduled clocks | 1,080 | 1,080 |
| Incomplete causal inputs | 66 | 47 |
| Matching BTC/ETH mark and trade direction | 74 | 71 |
| Qualified midpoint-room projections | 7 | 15 |
| Minimum to maximum initial margin before fees for those proposals | $214.96–237.37 | $164.22–202.73 |
| Production protected baskets | 0 | 0 |
| Testnet protected baskets | 0 | 0 |
| Unfunded price-only positive after base / stressed costs | 1 / 0 of 7 | 5 / 4 of 15 |
| Price-only gross / modeled costs | +$0.26 / $13.95 | +$7.16 / $23.69 |
| Price-only net / stressed net | −$13.69 / −$20.67 | −$16.53 / −$28.38 |
| Matched reverse net / always-long net | −$14.21 / −$13.13 | −$30.85 / −$19.30 |

The smallest production margin requirement was already above the $109.44 basket cap before fees. The testnet archive had empty planning minutes. Removing only the projected room check admitted 145 directional comparisons, of which 144 could be priced at the initial and deadline opens. Those endpoints returned −$279.78 after base costs. Comparison cash equity remained unchanged because no protected basket was admitted. Positive ten-minute price movements in the unfunded diagnostic cannot establish protected fills, true execution costs, funding postings or achievable returns. The seven and fifteen signals also fall below the campaign's required history for repeatable performance.

The independent rational check rebuilt all 2,160 decisions from 480 original public response hashes, verified the predicted cost arithmetic and checked the margin floor for every offer, including the two matched controls. No orders. [Signals and protected replay](range_reentry_results.json.gz) · [Price-only economic audit](range_reentry_endpoints.json.gz) · [Independent verification](range_reentry_checks.py)
