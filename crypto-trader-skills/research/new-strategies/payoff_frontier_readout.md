# How often could changing direction have saved a recorded trade?

All 209 three-contract longs and all 65 original baskets belonged to November 19, 2026 in India. The 418 matched entry and exit fills produced 49 winning legs, 14 winning baskets and a **$23.9012 net loss**. The question is how many of these same opportunities could have finished positive if direction could be chosen after the outcome was known, keeping the original clock, contract, quantity, recorded prices and commissions.

**Even perfect foresight permitted only 32/65 winning baskets (49.23%) if all coins took the same direction.** Letting every coin take its own best direction increased this to 35/65 (53.85%). At least 93/209 individual legs and 30/65 baskets could not cover their costs even under the most favorable permitted direction and short-funding assumption. A direction-only rule forced to take all four standard coins at all 31 exact-four clocks could never exceed 14/31 wins (45.16%) with one common direction. In that subset independent directions raised the maximum to 16/31 (51.61%).

| Same-fill group | Actual winning legs | Maximum winning legs¹ | Actual winning baskets | Best common direction | Best independent directions |
|---|---:|---:|---:|---:|---:|
| All compositions | 49/209 | 116/209 | 14/65 | 32/65 | 35/65 |
| Exact BTC, ETH, SOL, XRP | 29/124 | 64/124 | 7/31 | 14/31 | 16/31 |
| Other original compositions | 20/85 | 52/85 | 7/34 | 18/34 | 19/34 |
| Nov 18 UTC decision date | 13/58 | 36/58 | 6/20 | 14/20 | 14/20 |
| Nov 19 UTC decision date | 36/151 | 80/151 | 8/45 | 18/45 | 21/45 |

¹ This table reverses the sign of the recorded long funding for hypothetical shorts. Six legs had nonzero funding, totaling −$0.02931 signed and $0.03159 in absolute value. A short's funding was never observed. Holding its absolute magnitude fixed and allowing either sign gives a 115–116 range for winning same-fill legs (55.02–55.50%). Carrying the same signed funding onto a short gives 115. The two basket ceilings and the exact-four counts are unchanged across those cases. These conditional bounds rely on unchanged holding times and funding magnitude. The UTC split describes two parts of the same Indian trading day.

### Net payoff and the cost hurdle

With opposite funding on shorts, foresight raised same-fill net P&L from −$23.9012 to **+$5.1074** for one sign per basket or **+$7.6334** for independent signs. Relative to $21.8079 in total actual commission, this left little room for prediction error. Applying the best hindsight direction for each coin once for the whole day still lost $17.3113. Across the admissible funding signs the pooled common-direction ceiling was +$5.0465 to +$5.1097, and the independent-direction ceiling was +$7.5725 to +$7.6357.

To break even while trading every original clock and paying those fees, a common-direction model needed to predict the sign of **90.51% of the summed absolute pre-fee basket movement**, weighting each call by its dollar movement including signed funding. A model predicting each leg separately needed 87.04% by the corresponding leg-weighted measure. This is not a count of forecasts required to be correct. With symmetric funding, a right call earns the absolute movement and a wrong call loses the same amount, so the break-even share equals one half plus commission divided by twice total absolute movement.

| Price used at the two original fill timestamps | Long-only winning legs / baskets | Hindsight winning legs¹ | Best common-direction baskets¹ | Best independent-direction baskets¹ | Perfect common / independent net¹ |
|---|---|---:|---:|---:|---:|
| Actual executed price | 49 / 14 | 116 | 32 | 35 | +$5.1074 / +$7.6334 |
| Delta mark attached to each fill | 56 / 14 | 116 | 31 | 32 | +$4.9244 / +$7.1916 |
| Delta spot reference attached to each fill | 53 / 14 | 114 | 32 | 33 | +$4.2773 / +$6.5014 |

The denominator is 209 legs or 65 baskets. The same recorded commission is charged for every price substitution. Allowing both signs of short funding shifts mark-leg wins to 115–116; spot-leg wins to 113–114, common spot baskets to 31–32 and independently signed spot baskets to 32–33. Opposite-side fills could differ because bid and ask, price impact and execution times can change. Neither spot nor mark was an executable price commitment.

### Coin composition

| Coin | Actual positive | Best-direction positive¹ | Actual net | Best-direction net¹ |
|---|---:|---:|---:|---:|
| BTC | 10/47 | 23/47 | −$9.0078 | +$2.0375 |
| ETH | 16/61 | 29/61 | −$2.7295 | +$1.3180 |
| SOL | 8/36 | 23/36 | −$11.6178 | +$4.0182 |
| XRP | 15/60 | 39/60 | −$0.2753 | +$0.1788 |
| DOGE | 0/5 | 2/5 | −$0.2708 | +$0.0809 |

SOL provided the largest gross opportunity to improve the dollar outcome despite its poor realized result. XRP offered more potentially winning positions in count and very little total dollar headroom at three contracts. Market selection matters for both denominators and exposure. One day and five DOGE observations cannot justify ranking coins for future trades.

**Decision.** Test in advance whether an entry can be skipped when the prospective move is too small for its cost, then measure net dollars, participation and win rate together on new dates. Direction learning can help where price movements actually exceed costs. The fixed-clock, mandatory-entry, four-coin common-direction policy restricted its own achievable win fraction on this sample. An earlier filter based on the prior same-coin spot move admitted 13 baskets and lost $4.3002; that filter does not yet supply an effective abstention rule. [Previous chronological filter](fill_reference_readout.md)

### Reproduction

The full local audit reconciled the shared workbook to 418 fill-side commissions, 208 cashflow postings and six funding postings, then independently enumerated every direction combination in each basket. The public-only check reconstructs the same-fill all-cohort and exact-four conclusions from the shared workbook. Per-coin spot and mark reproductions require the private fill evidence. The published JSON includes only group aggregates and the workbook fingerprint. Run `python -B payoff_frontier.py --check-workbook` for the public check or `python -B payoff_frontier.py` for full reconciliation. [Aggregate evidence](payoff_frontier_results.json)
