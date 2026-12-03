# Could a separate session reproduce the four-coin timing comparison?

The next separately recorded five-market demo session produced **zero eligible four-coin rosters at eight previously scheduled observation times**. Every source window had a sealed native stream and its own earlier two-provider clock probe. The blocker was the market state at the decision. ETH's latest admissible book was more than three seconds old at all eight observations. BTC's book was over three seconds old at seven, and BTC breached the 30 bp spread check at seven. DOGE's book was too old at all four observations in the second window. There were no failures to establish publication before receipt on those three symbols' book channels. SOL and XRP passed the per-coin buy checks at every observation.

| Entry window on December 3, 2026 UTC | Prior scheduled observation clocks | Eligible individual longs per observation | Initially eligible four-market rosters |
|---|---:|---|---:|
| 20:00:33 | 4 | 3, 3, 3, 3 | 0 |
| 20:18:33 | 4 | 2, 2, 2, 2 | 0 |

Neither the all-long policy nor any other four-coin side assignment met the initial public checks. The matched denominator for the +1 second simultaneous, +1 to +4 second serial, and +4 second simultaneous comparisons is **zero**. Their conditional success rates are undefined. The preceding session produced six simultaneous +1s passes from sixteen initially eligible rosters. Its rates cannot establish retention in this session.

The source contains 30,707 records from a separately launched socket. In each of the two windows the whole sample consisted of the already scheduled t-70s, t-10s, t and t+600s calibration clocks. Every instant fell in phase 3 of the five-second publishing cycle. The next four seconds were within the captured period. A separate verification rebuilt all 80 initial coin/channel observations from time bounds, native update times, complete price levels and marks. This is a same-day diagnostic; the second session's enrollment itself depended on an earlier favorable calibration benchmark.

The original [multi-date quote-retention protocol](multiday_quote_retention_protocol.md) names a separate test on future dates without replacing a missed or unqualified observation. Its first planned December 4 decisions were 07:34:51 and 07:35:23 UTC. The current audit did not start or modify any collection. It measured no orders, fills, exits or P&L.

Run `python -B indep_dispatch_check.py` for offline reproduction. [Frozen replication](indep_dispatch_protocol.md) · [Per-clock reasons and public source fingerprints](indep_dispatch_results.json.gz) · [Original simultaneous comparison](dispatch_clock_readout.md)
