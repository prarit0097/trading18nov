# How much could R6 actually pay per side?

At the original 62 production-model basket prices, R6 earned **$8.1141 before charges on $55,050.5235 of entry-plus-exit turnover**. Total net would have broken even at **1.4739 basis points per side**. A strict majority means at least 32 winners; this needed costs below **0.5751 bp**. The median basket's break-even rate was 1.2795 bp. With even-sized groups, the midpoint median can be higher than the cost at which a majority wins.

At 8.9 bp, 21 of 62 won and the model lost $40.8809. Merely reaching zero net at that cost would require an extra $40.8809 of signed gross P&L, or 7.4261 bp of aggregate turnover. If each basket gained the same additional return proportional to its own turnover, an improvement strictly greater than 8.3249 bp would be required for a majority. The workbook and table round these cutoffs to four decimal places. The unrounded boundary is in the [results](r6_cost_hurdle_results.json).

## Cost thresholds by cohort

| Completed model baskets | Count | Aggregate break-even (bp) | Median (bp) | Cost for majority must be below (bp) | Extra to break even at 8.9 (bp) | Uniform extra for majority must exceed (bp) |
|---|---:|---:|---:|---:|---:|---:|
| Production, 62 independent opportunities | 62 | 1.4739 | 1.2795 | 0.5751 | 7.4261 | 8.3249 |
| Production, 37 running-account closes | 37 | 1.8538 | 1.9839 | 1.9839 | 7.0462 | 6.9161 |
| Production, paired demo dates | 14 | -0.3538 | -0.2059 | -0.9869 | 9.2538 | 9.8869 |
| Demo, paired dates | 14 | -1.1693 | -1.2605 | -1.9812 | 10.0693 | 10.8812 |
| Production, London | 14 | 6.3109 | 5.4806 | 3.6534 | 2.5891 | 5.2466 |
| Production, New York | 48 | 0.0954 | 0.0577 | -0.1613 | 8.8046 | 9.0613 |
| Historical July production account | 23 | 0.3010 | -0.0382 | -0.0382 | 8.5990 | 8.9382 |
| Historical August production account | 12 | 8.0325 | 1.3353 | 1.2022 | 0.8675 | 7.6978 |

For each leg, turnover equals three times the venue contract multiplier times the sum of its entry and exit prices. Signed gross is quantity times direction times the price change. Each basket's break-even rate is its gross divided by its turnover times 10,000. The pooled threshold uses sums before dividing. For a strict majority, sort individual rates in descending order and take the rate at position floor(N/2)+1. Charging exactly that rate leaves the marginal basket at zero. A negative threshold requires a subsidy for the applicable objective at those prices.

## Fixed-price sensitivity

Each cell gives **net winners / total modeled net USD** at the column cost. The number of completed baskets appears in the first column.

| Completed cohort (count) | 0 bp | 2.36 bp | 4.13 bp | 5.9 bp | 8.9 bp |
|---|---:|---:|---:|---:|---:|
| Production, 62 independent opportunities (62) | 33 / 8.1141 | 28 / -4.8778 | 27 / -14.6218 | 25 / -24.3657 | 21 / -40.8809 |
| Production, 37 running-account closes (37) | 21 / 6.0933 | 17 / -1.6640 | 17 / -7.4819 | 16 / -13.2999 | 13 / -23.1609 |
| Production, paired demo dates (14) | 7 / -0.4344 | 6 / -3.3319 | 6 / -5.5050 | 5 / -7.6782 | 5 / -11.3615 |
| Demo, paired dates (14) | 6 / -1.4418 | 5 / -4.3518 | 5 / -6.5343 | 5 / -8.7168 | 4 / -12.4159 |
| Production, London (14) | 9 / 7.7052 | 8 / 4.8238 | 7 / 2.6627 | 7 / 0.5017 | 6 / -3.1611 |
| Production, New York (48) | 24 / 0.4089 | 20 / -9.7016 | 20 / -17.2845 | 18 / -24.8674 | 15 / -37.7197 |
| Historical July production account (23) | 11 / 0.6624 | 8 / -4.5310 | 6 / -8.4260 | 5 / -12.3210 | 2 / -18.9228 |
| Historical August production account (12) | 8 / 9.9663 | 4 / 7.0382 | 4 / 4.8420 | 4 / 2.6459 | 4 / -1.0763 |

The 37 production account closes overlap the 62 standalone offers. The other signals were 20 overlaps and five planning vetoes in the original chronological model. London and New York partition the 62. The separate 14-clock paired comparison uses only clocks with completed baskets on both venues; nine further modeled demo admissions lacked exit prices. The earlier July/August rows use the original production-tick chronological cohorts and their own different dates. They provide a timing comparison, not additional independent validation of the 62 signals. [Production session study](r6_session_transport_readout.md) · [Earlier production comparison](positioning_public_results.json)

Only the London subset covered a hypothetical 5.9 bp rate among the two sessions (7/14 winners, +$0.5017). In August the aggregate could pay 8.0325 bp while a majority required below 1.2022 bp. In both cases dollar gains could be concentrated in a minority of baskets. The five cost levels are arithmetic sensitivities using identical decisions, fill assumptions and quantities. No rerouting, repricing, queue priority, realized rebate or maker fill is established. The independent checker reconstructed turnover separately from recorded fees and execution drag, used rational order statistics, and verified 40 scenario rows across eight overlapping cohorts. [Reconstruction](r6_cost_hurdle.py) · [Independent checker](r6_cost_hurdle_checks.py)

