# Did positive convergence estimates pass the protective order checks?

At 15:25 UTC, 48 of 621 recorded seconds had a stable four-coin direction and sufficient live mark and quote coverage to measure the cost hurdle. All 48 appeared profitable if prices converged fully to the mark. **Zero of the 48 passed the public price conditions for a protected IOC entry.** On every one, BTC breached both the 30 bp spread limit and the stop-to-target mark range. The six positive seconds capable of fitting a ten-minute trade in the recorded window were part of that same group. The original first opportunity remained the first; no later second replaced it.

The four morning recordings illustrate the other failure mode. All 168 sign-consistent seconds passed the public price and capped-risk checks, but zero could cover stressed costs. The best room estimated at the adverse IOC cap across those four recordings was −$0.9861. Seconds within a recording repeatedly use the same market state. They do not provide an independent sample of 168 or 48 trades.

| Recording | Scheduled seconds | Jointly fresh | Clear four-market direction | Positive at displayed prices after stressed costs | Clear direction and pass public execution checks | Positive even at capped price with checks |
|---|---:|---:|---:|---:|---:|---:|
| 05:35 | 621 | 57 | 54 | 0 | 54 | 0 |
| 06:05 | 621 | 46 | 41 | 0 | 41 | 0 |
| 06:20 | 621 | 45 | 34 | 0 | 34 | 0 |
| 06:35 | 621 | 45 | 39 | 0 | 39 | 0 |
| 15:25 | 621 | 55 | 48 | 48 | 0 | 0 |

These checks use the public price portion of the protected operator and a standardized $136.80 simulated account. On the 15:25 delayed attempt, BTC quoted $53,420.0 bid and $53,825.0 ask. The $53,841.10 capped IOC buy had a $54,918.00 take-profit while the live mark was $55,188.04. This was a public experiment and never created an exchange position. The independent schedule for the second prospective window remains 15:40 UTC. [Frozen diagnostic](frontier_cap_screen_protocol.md) · [Per-second results](frontier_cap_screen_1796311500.json.gz)
