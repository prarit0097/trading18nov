# Does the path into today's price range predict the next ten minutes?

The remembered market state in workbook family 5068 was frequent enough to test. At similar BTC distances from its average, a prior compression predicted **lower** returns on average than a prior expansion on both public venues. On ETH the direction was favorable, but the gross advantage was too small to cover expenses. The production model priced 35 standalone four-coin baskets with **4 net winners and −$24.38 total after costs**. This four-day development study leaves the strategy outside demo admission.

The original 60-minute rule goes long within 3 bp of its 14-hour average and short outside 54 bp, whichever side of the average price occupies. Between those levels it retains the previous state. The frozen comparison matched interior observations from opposite remembered states on present distance and side of the average. Each clock was used once per coin. November 28–December 1, 2026 had already been designated for development. No additional date was selected after the result. [Original source](https://www.fmz.com/strategy/426774) · [Registered economic test](memory_state_protocol.md)

| Hourly source observations | BTC | ETH |
|---|---:|---:|
| Total hourly observations | 96 | 96 |
| Current observation inside the band | 43 | 38 |
| Interior, remembered long / short | 12 / 31 | 9 / 29 |
| Distinct matched pairs | 11 | 7 |
| Matched pairs on the same UTC date | 3 | 0 |
| Matched pairs with both clocks flagged by other source families | 2 | 1 |

The last comparison excludes 5068, the three previously tested families and one foreign-feed strategy. It uses only the original **timing**, with no direction data from the ten remaining native families. Both clocks had to have an observable entry from one of those ten within the preceding hour. The timing restriction leaves too few pairs to claim generalization. Matching within four days does not remove all common market or calendar effects. [Source enrollment and complete matching](memory_state_source.json.gz)

| Pair outcomes, three contracts per individual leg | Complete pairs | Mean long-state minus short-state ten-minute price return | Pair net wins | Gross USD | Fees USD | Execution allowance USD | Net USD | Stress net USD | Opposite net USD |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Demo BTC | 11 / 11 | −3.87 bp | 0 | −0.75 | 4.64 | 2.36 | −7.75 | −11.26 | −6.25 |
| Production BTC | 11 / 11 | −1.12 bp | 0 | −0.21 | 4.64 | 2.36 | −7.21 | −10.71 | −6.80 |
| Demo ETH | 4 / 7 | +24.43 bp | 1 | +0.50 | 0.47 | 0.24 | −0.21 | −0.57 | −1.21 |
| Production ETH | 7 / 7 | +10.13 bp | 1 | +0.36 | 0.82 | 0.42 | −0.88 | −1.50 | −1.60 |

Each complete pair represents two separate market clocks and pays a round trip on each. The three unpriceable ETH demo pairs have unknown results. In the independent-family timing subset the two BTC pairs returned −$0.69 on each venue, and the single ETH pair returned −$0.07 demo and −$0.13 production. Neither side of any pair can be selected for live entry using this retrospective matching.

**Four-coin account feasibility.** A separate policy offered all 43 causal BTC interior states at the fixed clock, including those later left unmatched. All four markets took the same remembered direction. On production, 35 standalone baskets closed, four planning minutes lacked activity, two entry minutes had insufficient size and two admitted exits remain unresolved. Resolved totals were gross +$3.44, fees $18.44, execution allowance $9.38 and net −$24.38 (stressed −$38.29). Matched reverse net was −$31.26 and always-long net was −$30.21 on the same 35 clocks. The sequential account had booked −$9.19 across 13 closes before an unresolved exit, leaving terminal net and drawdown unknown. Demo recorded 38 inactive planning minutes, three insufficient entries and two unresolved standalone exits, with zero complete four-coin closes. No account orders were placed.

Independent verification rebuilt the hourly memory and pairing from the sealed price inputs, checked the timing against the ten other strategies, reconciled 132 endpoint comparisons across candidate and control directions, and repriced 420 protected leg occurrences across the three four-coin policies. Those controls reuse the same market observations. [Per-pair and policy outcomes](memory_state_results.json.gz) · [Market and source reconstruction](memory_state.py) · [Price comparison](memory_state_price.py) · [Verification](memory_state_checks.py)
