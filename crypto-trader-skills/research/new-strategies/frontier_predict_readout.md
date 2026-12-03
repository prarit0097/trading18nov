# Could past fee coverage identify the next affordable price move?

**Decision: keep this selector in research.** Of the 24 baskets that could be classified using a workbook already saved before entry, 3 of 11 high-scoring baskets and 3 of 13 low-scoring baskets had enough price movement to pay fees with a perfectly chosen common direction. That is a 4.20 percentage-point difference. Its 95% four-basket block-bootstrap interval stretches from −30.00 to +37.06 points. Ranking by the continuous score gave AUC 0.611. The selected baskets still lost money even when granted the better common direction after the fact.

| Prediction | Room to cover fees | No room to cover fees | Baskets | Observed cover rate |
|---|---:|---:|---:|---:|
| High | 3 | 8 | 11 | 27.27% |
| Low | 3 | 10 | 13 | 23.08% |

The original 209 verified demo legs formed 65 decisions in one Indian accounting day. For a leg to count as past evidence, a strictly earlier committed workbook had to show it verified with its exit, fees and funding. We inspected all 55 workbook versions in the pinned campaign history. Thirty-six decisions preceded the first available workbook checkpoint. Five more lacked four verified prior legs for at least one coin. The first 32 decisions yielded no scorable forecasts. All 24 scored baskets came from the later 33, preventing a comparison across halves. The nearest qualifying checkpoint preceded its scored decision by 146.89 seconds; the nearest included source exit preceded its decision by 643.33 seconds. These timestamps demonstrate earlier local publication in the workbook history, while the strategy's actual use of these numbers at the time is unknown.

For each coin, the score compared the last three verified legs' cost-cover frequency to all its available prior verified legs. Both inputs ignore direction. The basket forecast used their equal-coin mean, and no observed score equaled the zero cutoff. Subsequent labels sum the four or fewer trades before choosing one common direction. A basket can therefore miss even when several coins individually covered fees. The signal assumes the recorded coin composition was knowable before entry. [Frozen protocol](frontier_predict_protocol.md) · [Original after-fee ceiling](payoff_frontier_readout.md)

| Outcome in USD | All 24 scored baskets | 11 selected | Equal-risk baseline | Selection minus matched |
|---|---:|---:|---:|---:|
| Recorded planned risk | 141.37288 | 55.94194 | 55.94194 | 0.00000 |
| Best common direction in hindsight | −1.33254 | −0.47112 | −0.58154 | +0.11042 |
| Actual long P&L after costs | −10.40920 | −2.89377 | −3.46986 | +0.57609 |
| Best separate direction per coin in hindsight | −0.48654 | −0.06012 | −0.29916 | +0.23904 |

The comparator allocates the selected amount of recorded planned risk across all scored opportunities within the same chronological half and coin composition. Only two of six such groups contained both accepted and rejected baskets. It measures a selection difference at equal aggregate risk. The fractional allocation itself is a benchmark. The long result uses actual observed fills. The two hindsight rows assume the same entry/exit prices and opposite short funding. None introduces another order.

The interval resamples contiguous four-basket blocks across the original 65 decision slots and retains missing forecasts in place. Of 4,000 draws, 3,981 contained both forecast classes. Resampling only the later 33 gives −28.48 to +35.35 points. Neither interval tests another day or proves a profitable direction rule. The independent checker used first appearance in historical commits, verified unchanged published source figures, and reproduced all four cells, the selected long result and the tied-rank AUC. [Aggregate results](frontier_predict_results.json) · [Rebuild](frontier_predict.py) · [Independent check](frontier_predict_checks.py)

