# Where the November demo account lost money

The exchange attached a spot and a mark reference to both actual taker fills of each of the 209 three-contract longs. The combined spot movement over their exact holding periods was **+$0.50834**. The change in mark relative to spot was −$0.11744. That left +$0.39090 of mark movement before execution or fees. The entries averaged worse than the mark in dollar-weighted aggregate (−$1.06982) and the exits also contributed a loss (−$1.38508). The resulting −$2.06400 gross, less $21.80788456 of actual commission plus −$0.02931362 of funding, reproduces the **−$23.90119818** net from the Trades sheet. These are signed totals over the recorded day. For example, the sum of absolute spot moves across positions was $28.27999. [Aggregate decomposition and per-coin figures](fill_reference_results.json) · [Workbook and source checks](fill_reference.py)

SOL accounted for −$2.05397 of the −$2.45490 combined entry and exit difference versus marks. BTC's combined difference was less than one cent. Perpetual marks and index references can differ from executable prices. The observed difference includes the effect of when the references and trades were reported. Substituting the same marks for the actual fills would have produced 56 profitable legs instead of 49 and a net loss of $21.44630 after the actual charges. The number of profitable baskets stays at 14 of 65. Substituting spot instead produces 53 profitable legs, 14 profitable baskets and a $21.32885 loss. No executable trade at either reference is assumed.

### Did the last completed trade help choose the next basket?

On each original decision we compared the last completed spot move for each proposed coin with what its previous real trade had cost. The registered filter only used prior same-coin trades closed less than one hour before batch creation. Every coin in a proposed basket had to have prior evidence. Quantities stayed at three contracts. Accounts that followed the filter alone would not necessarily observe hypothetical skipped fills. [Frozen method](fill_reference_protocol.md)

| Actual historical cohort | Selected | Net-positive baskets | After-fee net |
|---|---:|---:|---:|
| All original basket compositions | 13 | 4 | −$4.30023 |
| First 32 decisions | 6 | 3 | −$1.80593 |
| Last 33 decisions | 7 | 1 | −$2.49431 |
| Exact BTC, ETH, SOL and XRP subset | 5 | 1 | −$3.47654 |

Among the remaining baskets, 49 failed the cost comparison (10 winners, net −$16.27044) and three lacked usable recent history (zero winners, net −$3.33053). The 13 selected averaged a $0.331 loss; the 49 rejected averaged a $0.332 loss. This filter supplied no material improvement in mean net payoff on its source day. It does not qualify for an account order. The dated ledger contains no independent second trading day for this same-fill test.
