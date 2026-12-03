# Could the only positive #4828 demo basket have sold at the prior prices?

The November 25 winner retained a positive modeled return when entry and exit prices ranged across the observed one-minute candles. Its result after stressed costs ranged from **+$2.19 to +$5.30**, compared with the original +$4.62. However, every coin traded below its own prior-minute closing price throughout the entry minute. The separately registered rule to sell only at or above that prior close would have missed the winner on **all four legs**. The earlier experiments' buy-only planner supplies no original sell-limit price. This retrospective sensitivity does not establish any executed trade. [Original result](reversal_price_readout.md) · [Earlier transfer](reversal_transfer_readout.md) · [Frozen sensitivity rules](printed_floor_protocol.md)

| Native demo historical block, UTC 2026 | Original signals | Fully priced shorts | All four opens meet floor | All four highs reach floor | All four lows meet floor |
|---|---:|---:|---:|---:|---:|
| Original, July 14–20 | 36 | 1 | 0 | 1 | 0 |
| Original, Nov 25–Dec 1 | 17 | 3 | 1 | 1 | 1 |
| Transfer, Aug 14–20 | 11 | 0 | 0 | 0 | 0 |
| Transfer, Nov 14–20 | 9 | 3 | 0 | 2 | 0 |
| Total | 73 | 7 | 1 | 4 | 1 |

For the only four-coin opening print to satisfy the new floors, even the most favorable modeled combination lost **$1.13** after stressed costs. All four portfolios with any potentially floor-compatible prices in the entire entry minute had a strictly negative stressed upper bound. In the other three, at least one coin's high missed the floor. Separate per-leg prints do not establish simultaneous prices, displayed quantities, or a four-leg fill.

| Winner on Nov 25 at 15:05 UTC | Price required by prior-close sell rule | Highest print during entry minute |
|---|---:|---:|
| BTCUSD | 58,602.50 | 58,584.50 |
| ETHUSD | 1,660.50 | 1,660.45 |
| SOLUSD | 68.5150 | 68.4260 |
| XRPUSD | 0.9080 | 0.9030 |

**What the price test covers.** The seven original baskets already passed the earlier model's three-contract admission and completed the 1% stop, 2% target, ten-minute simulation. At each exchange tick price in every entry minute's low-to-high range, the study recalculated the protective trigger, next active exit minute and target clamp. It then priced both exit-minute trade extremes with the original fees and execution allowance (5.9 and 3 bp per side, 1.5× under stress). All 19,828 candidate leg entry prices on the 28 legs returned observable modeled exits. No missing branch affected the bounds. The six other baskets had negative stressed upper bounds even without an entry floor.

Minimum and maximum are independent legwise bounds. Same-minute ordering of marks and executions is unknown. Repricing might change admission; neither the original nor the new floor establishes an order-book fill. The 66 other signals retain their original missing or rejected status and supply no additional evidence for or against execution.

**Decision.** Keep #4828 unqualified. This result identifies exactly what another observation would have to verify: whether an actual contemporaneous bid can fill all four legs at a price concession known before the order. More candle replays at the same clocks cannot recover that evidence.

Run `python -B printed_floor_replay.py` with the portable inputs or append `--raw` to re-extract the original study receipts. The independent verifier recalculates each tick with the earlier mark and execution checker. [Portable source prices](printed_floor_inputs.json.gz) · [Unrounded leg and portfolio results](printed_floor_results.json.gz) · [Replay](printed_floor_replay.py) · [Independent verifier](printed_floor_checks.py)
