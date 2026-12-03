# Did the strongest closes outperform after a common shock?

Among 1,440 scheduled observations, 45 met the frozen shock-and-recovery conditions. Public production trade data priced 44 four-coin baskets. Three made money after costs (6.8%), and base modeled net was **−$35.86**. Seven complete testnet baskets all lost money. The recovery ranking did not produce an edge sufficient to pay trading costs on either venue in either block. The candidate stays outside the demo loop. [Frozen rule and workbook motivation](shock_recovery_protocol.md) · [Individual decisions](shock_recovery_results.json)

All four coins first had to move in the same direction over fifteen minutes, with a median move greater than 17.8 bp. We then watched the following five minutes. Two coins needed to close above the midpoint of their own mark-price range and two below. The first pair went long and the second short, three contracts per coin. The final input minute ended sixty seconds before the decision. Both venues used identical directions from the public testnet marks; pricing and liquidity were assessed separately. This uses the composition of the response to a common shock, extending the workbook investigation beyond the original all-long, relative-return extrapolation and buyer-volume rules.

| Independent opportunity result | Nov 11–20 demo | Nov 11–20 production | Nov 22–Dec 1 demo | Nov 22–Dec 1 production |
|---|---:|---:|---:|---:|
| Signals from 720 clocks per block | 28 | 28 | 17 | 17 |
| Entered baskets lacking a measurable exit | 6 | 1 | 1 | 0 |
| Inactive prior trades or insufficient entry volume | 16 | 0 | 15 | 0 |
| Fully priced baskets | 6 | 27 | 1 | 17 |
| Positive after costs | 0 | 2 | 0 | 1 |
| Gross P&L | +$0.46 | +$0.86 | −$1.00 | −$0.12 |
| Commissions plus added execution cost | $4.97 | $23.12 | $0.79 | $13.47 |
| Base net | −$4.51 | −$22.27 | −$1.79 | −$13.59 |
| Net at 1.5× costs | −$7.00 | −$33.83 | −$2.18 | −$20.32 |

Across the 27 jointly priced first-block production opportunities, candidate, always-long and reversed directions returned −$22.27, −$32.41 and −$23.98, respectively. In the second block the corresponding 17 outcomes were −$13.59, −$5.45 and −$13.51. The controls were scored at the same candidate admission times. On all eligible testnet marks, average costed ten-minute P&L after a qualifying shock was −$0.815 and −$0.816 in the two blocks. For otherwise eligible range splits without a qualifying shock, averages were −$0.851 (45 clocks) and −$0.737 (56 clocks). The shock condition's modest relative advantage in the first block reversed in the second.

The chronological account model started with $136.80 per venue and block, allowed up to 5× leverage and 80% combined margin, and checked a $10 planned per-leg loss and $30 daily loss allowance. The model used 1% stops, 2% targets, a ten-minute deadline, and requisite volume in both selected trade minutes. The first testnet block closed two baskets at −$1.66 before an unresolved exit. The second had no complete close before suspension. The first production account closed 14 baskets at −$10.98, had one planning veto and then suspended on an unknown exit. None of these three accounts has a known terminal result. The second production account has a known ending result: 17 closes, **−$13.59 terminal net and $13.59 maximum close-to-close drawdown**.

Both blocks have been used in earlier project research, and the same periods and conditions on two venues do not constitute four independent trials. Native tick sizes were applied, particularly BTC at $0.10 on testnet versus $0.50 in production. Contract quantities matched. The historical traded-minute volumes cannot establish the order-book depth present at the minute open. The independent verifier rebuilt all 1,440 classifications, including the one-minute information cutoff, and checked 1,140 candidate/control leg outcomes (including missing prices), fees, reserved risk and chronological drawdown. No orders were sent. [Public input receipts](shock_recovery_inputs.json.gz) · [Independent verifier](shock_recovery_verify.py)
