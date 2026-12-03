# Positioning strategies at one-minute resolution

The three previously registered positioning rules had 48 attempted historical baskets at 41 different market times. This check requested one-minute public Delta trade and mark candles for every attempted basket, including the original 13 unresolved attempts. It retains the original admission times, directions and three-contract sizes. An entry or deadline with no active trade minute is unknown. No account orders were submitted. [Original outcomes](round6-results.json) · [One-minute market inputs](positioning_minute_tape.json.gz)

| Rule | Attempts | Trade-trigger fully priced | Trade-trigger wins | Known net USD | Mark-trigger fully priced | Mark-trigger wins | Known net USD |
|---|---:|---:|---:|---:|---:|---:|---:|
| Position build | 14 | 8 | 0 | −12.11 | 8 | 0 | −8.09 |
| Large-trader divergence | 28 | 10 | 4 | +5.84 | 9 | 2 | −5.72 |
| Deleveraging reversal | 6 | 3 | 2 | −5.15 | 3 | 2 | −3.02 |

Each total covers the baskets with sufficient data for that model. Comparing identical opportunities changes the interpretation of the divergence result. Eight divergence baskets could be priced under all three assumptions. On those eight, the original five-minute model lost $1.70, the one-minute trade-trigger model lost $1.71 and the mark-trigger model lost $5.09. Trading the full 28 attempts has unknown net P&L. The positive $5.84 on ten trade-trigger baskets cannot establish an executable edge. [Per-leg details and coverage](positioning_minute_results.json)

The trade-trigger variant uses one-minute trade ranges, adverse-first ambiguous touches and opening gap prices at a stop. The other variant tests the mark-price triggers used by the account bracket, values a triggered exit at the next active minute's open only if the immediately following minute is active, and caps favorable improvement on a target. Both use a ten-minute deadline, conservative costs and unchanged signs. Neither observes order queues, exchange acknowledgments or exact fills. These sensitivity calculations do not reopen candidates or change account P&L. Reproduce with `python -B positioning_minute.py score`. [Scoring and capture](positioning_minute.py)
