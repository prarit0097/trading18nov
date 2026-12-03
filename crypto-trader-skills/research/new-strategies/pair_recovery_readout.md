# Did opposite recoveries in two crypto price ratios cover costs?

None of the three directions detected before the projection gate had enough room to cover modeled costs. There were **zero registered trades across 1,008 decisions**. Ignoring just the projection gate produced three production candle losses, with **−$3.58 total net** and **−$4.79 stressed**. None of the three could be priced on demo under the original activity and size requirements.

| UTC window | Scheduled | Feature missing | At least one ratio failed | Market/mark disagreement | Same signed recovery on both pairs | Directions before cost gate | Passed costs |
|---|---:|---:|---:|---:|---:|---:|---:|
| July 14–20 | 504 | 222 | 281 | 0 | 0 | 1 | 0 |
| Nov 25–Dec 1 | 504 | 147 | 353 | 1 | 1 | 2 | 0 |

The July event projected $0.21200 gross against $1.29100 in stressed costs. The November events projected $0.07051 and $0.06096 against about $1.17 and $1.18. Each forecast reused the most conservative remaining log-ratio distance from the two streams, split between the long and short legs. It did not assume a market fill or infer that the historical ratio would return. The required partial recoveries came from ETH/BTC and SOL/XRP trade and mark samples ending a full minute before the decision.

At the same ungated production clocks, the candidate lost $1.06 in July and $2.52 in November. The reverse lost $0.67 and $0.60, and the all-long control lost $0.88 and $2.21. July demo lacked sufficient opening volume at its sole clock. Both November demo candidate clocks lacked an active planning minute. No execution price was imputed. The mechanical size, protective exits, 5.9 bp fees and 3 bp modeled execution allowance per side were identical by arm and only the directions changed. The historical windows have been used elsewhere. The study provides neither native trade outcomes nor a qualified candidate.

[Frozen design](pair_recovery_protocol.md) · [Replay](pair_recovery.py) · [Independent checks](pair_recovery_checks.py) · [Result and source hashes](pair_recovery_results.json.gz)
