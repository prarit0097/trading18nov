# How much bid depth could we see below the planned protective stop?

All 16 previously admissible four-coin long baskets passed the initial public quote, portfolio and bracket checks. The native snapshot displayed 15 bid prices per market. After stripping away bids above each planned 1% stop, the remaining book had enough volume for all three SOL and XRP contracts at every observation. **The displayed DOGE and ETH books never extended to their stops.** Consequently none of the 16 original baskets had a complete four-leg value for this stress.

| Contract | Observations with three contracts visible at or below stop | Depth evidence relative to the planned stop | Residual slippage cost on three contracts |
|---|---:|---|---:|
| DOGEUSD | 0/16 | Deepest retained bid still 57.47–57.84 bp above stop | Unknown |
| ETHUSD | 0/16 | Deepest retained bid still 82.24–84.94 bp above stop | Unknown |
| SOLUSD | 16/16 | Three remaining contracts could be priced | $1.0950–$1.3236 |
| XRPUSD | 16/16 | Three remaining contracts could be priced | $0.0006–$0.0141 |

For SOL, charging this slippage on top of original nominal planned loss, including the original conservative fees and buffer, produced $4.14076–$4.38033 per leg. XRP produced $0.53276–$0.54629. Both are below the $10 planned-risk ceiling in the measured scenarios. The full $30 basket threshold cannot be evaluated for these residual ladders. The worst cases cover every admissible initial cap and book at the corresponding observation.

These are 16 selected seconds in the same December 3 session, out of 30 original decision clocks. The experiment removes all displayed buy orders above the protective stop from the **entry-time** book, then sums visible quantity at successively lower prices. It measures the limitations of those snapshots. A future market can lose, gain or replenish orders. A genuinely deep but tightly spaced book can have all of its nearest 15 levels above a stop. The original observations therefore cannot establish that a stop would fail, quantify true stop slippage for the missing markets, or justify changing the risk limit. Measuring those outcomes requires a feed that actually spans the stop price or contemporaneous depth and protection receipts around an observed trigger.

Run `python -B stop_ladder_check.py` to verify the clock-bounded frames, original stop ticks, remaining bid quantities, and reported costs against the archived native feed. The checker cross-checks its decimal book walk with a separate rational calculation. [Frozen diagnostic](stop_ladder_protocol.md) · [Per-clock and per-leg results](stop_ladder_results.json.gz) · [Original eligible baskets](dispatch_clock_readout.md)
