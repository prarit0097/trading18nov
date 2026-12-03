# Independent check of three ten-minute market-order windows

Two entry books passed the relative timing test, at 03:15 and 03:45 UTC on December 3. Both could support all 16 proposed three-contract direction combinations under the modeled risk and margin budget. Even a hindsight choice of the best direction for each leg and the best observed common exit second produced a loss in both windows. The 03:30 entry was unavailable. Under the strict local-clock interpretation, none of the three entries and none of the 1,800 four-coin exit seconds passed. [Full independent results](quote_path_independent_results.json)

| UTC entry | Valid relative exit seconds / 600 | Best net at any observed second | Best net with 1.5× costs | Best net at 600 seconds | Best deadline with 1.5× costs |
|---|---:|---:|---:|---:|---:|
| 03:15 | 285 | −$0.187334 at 450 s | −$0.584750 at 450 s | −$0.657912 | −$1.055118 |
| 03:30 | 269 | Entry unavailable | — | Entry unavailable | — |
| 03:45 | 255 | −$0.029089 at 451 s | −$0.426884 at 451 s | −$0.499040 | −$0.896310 |

The 03:30 BTC and XRP snapshots were respectively 3.956 and 4.247 seconds old when the exchange published them, exceeding the 3-second bound. Across the twelve entry legs the exchange publication timestamps led local receipt by approximately 87–117 milliseconds. This explains the entry failure under strict time ordering. It cannot identify the true physical clock offset.

For the two usable relative entries, the four first post-boundary receipts spanned 230 ms and 98 ms. The largest spans among complete exit buckets were 307, 501 and 419 ms respectively. No selected book was replaced by another recorded native snapshot before its bucket's final selected receipt. In 9, 6 and 1 of the valid relative exit seconds, at least one selected exchange update was over 3 seconds old by the final local receipt. Each second is a modeled, asynchronous public-book observation. Missing seconds and unobserved fills remain unknown. The retrospective sign and exit choices provide no trading policy. [Preregistered diagnostic scope](quote_path_protocol.md)

Across fixed directions, peak-to-trough decline on observable net liquidation values ranged from $0.94125 to $1.51933 at 03:15 and $0.94622 to $1.68059 at 03:45, including zero initial P&L in each path. These are sparse marking sensitivities; they cannot establish continuous drawdown or account P&L.

The independent checker validates source registration/terminal events and sequence, selects the first native book strictly after each boundary by binary search, checks levels and sizes, recomputes the risk reserve, constructs all fixed-direction outcomes and independently maximizes each leg at every valid second. It matched all 7,212 selected symbol receipts and every configuration's extrema, deadline, cost stress and next-second profit counts against the primary result. [Independent checker](quote_path_independent.py) · [Primary result](quote_path_results.json)
