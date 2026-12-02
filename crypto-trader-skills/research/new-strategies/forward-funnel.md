# How often the four-coin studies had a usable opportunity

From 19:20 through 20:45 UTC on December 2, 2026, the two public Delta demo observers recorded 18 distinct five-minute decision times. Both observers sampled 14 of those times. One time produced a complete four-coin passive proposal. Two rules proposed prices at that same time. The signed basket study produced zero four-coin signals. These are public proposals and observations. The receipts cannot establish executions or a winning percentage.

| Stage | Original observation window | Successor decisions at 20:40 and 20:45 | Combined |
| --- | ---: | ---: | ---: |
| Passive decisions observed | 16 | 2 | 18 |
| Passive decisions within the time window | 15 | 2 | 17 |
| All four passive histories complete and on time | 2 | 0 | 2 |
| Unique times with a four-coin passive candidate at decision and placement | 1 | 0 | 1 |
| Signed basket decisions with all 8 historical series | 12 | 2 | 14 |
| All four coins passed the signed basket’s initial activity and price checks | 5 | 1 | 6 |
| Those clocks also clear of a funding boundary | 4 | 1 | 5 |
| Signed basket clocks with at least one four-coin signal | 0 | 0 | 0 |
| Signed basket clocks with four fresh decision books | 0 | 0 | 0 |

**Passive study.** Only 19:40 and 20:20 had all 24 required bars on every coin within the decision window. Both were clear of the funding boundary. At 19:40, both the peer-dip bid and the volume-node rule generated four prices that passed the decision and placement checks. At 20:20 neither generated four prices. Incomplete two-hour histories affected XRP at 11 times, SOL at 10, and ETH at one; some overlapped. A missing history leaves that rule’s four-coin decision incompletely observed. It cannot show that the underlying market lacked an opportunity. The initial and revised collectors used different quote-freshness checks, which are retained as recorded.

**Signed basket study.** The raw trade and mark histories were present on all 14 clocks. Eight had zero traded volume in the latest five-minute candle on at least one coin. XRP was inactive on seven clocks, SOL on three, and the two coincided on two clocks. The other six clocks had sufficient inputs to evaluate the registered price rules. None met the conditions for a simultaneous four-coin position. No complete executable book was observed under the three-second freshness rule, but an improved quote feed alone would have admitted zero additional signals on these clocks.

The observation window covers one session, and consecutive decisions reuse 23 of 24 historical bars. It supports the observed counts above. Estimating a dependable waiting time or applying an independent-trials confidence interval would overstate the evidence. The [per-clock audit](forward-funnel.json) includes the public source identities, receipt digests, raw rule counts and the 20:46:15 UTC cutoff.
