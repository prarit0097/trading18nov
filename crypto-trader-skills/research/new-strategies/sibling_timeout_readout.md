# Could another coin’s realized loss have triggered an earlier exit?

All 209 verified three-contract demo legs closed at or after their own ten-minute deadlines. The ledger records all 209 as timer exits. It contains no earlier realized stop or target exit to use as a signal for the other coins. Sixty of the 65 baskets with fills contained at least two filled legs, and 34 contained all four. This is one trading day.

For each open leg, the test compares its original first-fill-plus-600-second deadline with the earliest exchange closing fill of a different leg in its original basket. It then repeats that comparison using only siblings that eventually recorded a net loss. The reported seconds are optimistic bounds: they assume an immediate, cost-free response at the exchange fill time. The archive does not prove when the observer learned that the sibling had closed or its fees and funding had settled.

| Time strictly remaining until the target leg’s deadline | Multi-leg baskets with a target | Target legs (of 204) | Target legs with a losing sibling | Fully filled baskets with a target | Target legs in full baskets (of 136) |
|---|---:|---:|---:|---:|---:|
| Any positive time | 35 | 58 | 45 | 27 | 46 |
| More than 1 second | 28 | 37 | 30 | 22 | 31 |
| More than 3 seconds | 9 | 9 | 7 | 9 | 9 |
| More than 5 seconds | 1 | 1 | 1 | 1 | 1 |
| More than 10 seconds | 0 | 0 | 0 | 0 | 0 |
| More than 60 seconds | 0 | 0 | 0 | 0 | 0 |

Among the 58 legs with any positive time, the median remaining window was **1.581389 seconds**, and the maximum was **5.027572 seconds**. A strategy that decides during minutes one through nine cannot use another leg’s realized outcome from the same basket in this ledger. A prospective rule based on contemporaneous quotes would require market prices and received timestamps available at its actual decision time. Counts of early quote movements or simulated stop touches are different evidence. [Historical minute-open comparison](census_exit_room_readout.md) · [Earlier timeout and quote studies](deadline_flexibility_readout.md)

The checker joins verified workbook entry/exit quantities to separately recorded exchange fills and the saved deadline, using microsecond-resolution exchange times. Excel timestamps agree within their millisecond precision. A separate implementation enumerated each target and its siblings directly and reproduced the counts. The public result exposes grouped quantities, timing bounds and the SHA-256 of the original workbook. It includes no account, order or fill identifiers. Running `python -B sibling_timeout.py` displays the grouped result. Only an explicit `--private-directory` and `--workbook` pair opens the corresponding local records for verification. [Aggregate results](sibling_timeout_results.json) · [Offline checker](sibling_timeout.py)

