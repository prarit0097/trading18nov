# How often could any four-coin direction clear costs?

Across 14 eligible March dates, all four Delta marks were observable at both ends of **1,008 non-overlapping ten-minute intervals**. On **721** intervals the best of the 16 possible long/short assignments in hindsight cleared the base round-trip cost; on **545** it cleared costs increased by 50%. These are upper bounds for mark-to-mark endpoint movement at three contracts per asset. Intraperiod stops, targets, depth, funding and executable prices could produce different results. [Captured candles and dates](residual_newdays_readout.md)

At every clock the original planner received only thirteen preceding completed trade candles and the static product specifications. With independent starting equity of $136.80, a flat account, zero prior daily loss, a 5× leverage ceiling, 80% margin cap, $10 per-leg and $30 total daily risk limits, **360** clocks admitted directions. At each of those clocks all 16 assignments passed. At 420 clocks the planner or its direction-aware reserve rejected all 16. On 212 clocks the last trade candle lacked activity. Another 16 had gaps in recent trade history. The experiment resets account assumptions at every clock, so it cannot estimate the effects of actual cash depletion, open exposure or prior losses. [Day-level results, input hashes and fixed random seed](residual_ceiling_results.json)

| Direction choice | All 1,008 clocks, wins | 360 plan-feasible clocks, wins | 95 plan-feasible frozen signals, wins | Sum of mark changes after estimated costs on 95 signals |
|---|---:|---:|---:|---:|
| Best direction after observing each outcome | 721 | 244 | 64 | +$72.84 |
| Always long | 256 | 115 | 26 | −$99.26 |
| Always short | 384 | 98 | 30 | −$79.98 |
| Price-independent seeded random direction | 296 | 98 | 30 | −$88.84 |
| Frozen residual directions | — | — | 23 | −$106.38 |

**Direction selection and trading costs both constrained this rule.** Among the 95 signal clocks with a feasible plan, 31 could not clear costs under any direction. The remaining 64 had a profitable hindsight assignment, but only 23 worked under the frozen signal. Across all 360 feasible clocks, 1,576 of 5,760 direction/time combinations cleared costs (27.4%). The expected net from uniformly random signs at these clocks sums to −$338.00, equal to the estimated trading costs. These sums are diagnostics across fixed-capital offers and cannot be booked as realized P&L. The earlier execution-model replay had two fully priced simulated baskets, one unobservable entry and one unobservable exit. [Original replay](residual_newdays_results.json)

At each date and clock, each sign multiplies its own signed dollar mark change. The exact maximum sums the four absolute dollar changes and subtracts the same modeled round-trip cost on all legs. Explicit enumeration of 16 signed baskets agrees with that identity on every clock. An independently written verifier recomputed the ceiling directly from archived mark opens and known contract sizes. The daily JSON includes each control, positive counts, sample counts and signed sums. [Replay](residual_ceiling.py) · [Independent check](residual_ceiling_checks.py)

```powershell
python -B residual_ceiling.py
python -B residual_ceiling_checks.py
```
