# Can a native queue depletion pay for a three-contract trade?

The rule compares bid and ask contracts lost over sixty seconds on a price range visible in both snapshots. It projects the larger net change through the new displayed ladder, prices the next three contracts there, and deducts the current spread and stressed round-trip costs. A disappearing order could be a cancellation. Published depth alone cannot show who caused it or whether it will repeat. [Registered rule](sweep_depletion_protocol.md)

| Sample on December 3, 2026 | Clocks | Coin offers | Signed within visible depth | Positive projected stressed room | Priced directional endpoints | Net wins | Aggregate net USD | Qualified portfolio endpoints |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Earlier tape, diagnostic | 3 | 12 | 8 | 1 | 7 | 1/7 | −$1.7724 | unverified |
| New prospective tape | 2 | 10 | 7 | 2 | 4 | 2/4 | −$0.3422 | 0 |

The individually positive prospective legs can be evaluated separately. 19:20:30 SOL short projected +$1.1450 stressed room and its ten-minute signed net was unavailable at the registered price endpoints. 19:20:30 XRP long projected +$0.0136 stressed room and its ten-minute signed net was −$0.0105. They did not constitute a four-coin portfolio.

Net wins count individually signed coin movements with a complete three-contract crossed-book exit after ten minutes. Those diagnostics also include signed proposals that failed the cost gate. One portfolio entry would require four independently positive legs plus fresh native depth, mark, bracket, margin and planned-risk checks. The earlier tape had already been used and lacks a contemporary mark or UTC calibration. Its outcomes are diagnostics only. The later sample was registered before either window. Two windows on one day cannot establish a repeatable win probability. [Earlier observations](sweep_depletion_early.json.gz) · [Prospective observations](sweep_depletion_market.json.gz)

| Entry UTC | Coin | Signed direction | Projected stressed room | Decision reason | Actual-book ten-minute net diagnostic |
|---|---|---|---:|---|---:|
| 03:20:00 | BTC | long | — | outside displayed ladder | unavailable |
| 03:20:00 | ETH | long | −$0.0942 | fee or spread | −$0.0977 |
| 03:20:00 | SOL | long | −$0.6941 | fee or spread | −$0.5575 |
| 03:20:00 | XRP | long | −$0.0080 | fee or spread | unavailable |
| 03:30:00 | BTC | — | — | missing book | unavailable |
| 03:30:00 | ETH | short | −$0.1330 | fee or spread | −$0.1427 |
| 03:30:00 | SOL | short | −$0.6935 | fee or spread | −$0.6957 |
| 03:30:00 | XRP | — | — | no consistent direction | unavailable |
| 03:40:00 | BTC | long | −$0.5201 | fee or spread | −$0.3171 |
| 03:40:00 | ETH | long | −$0.1482 | fee or spread | −$0.0453 |
| 03:40:00 | SOL | long | +$1.1271 | ioc checks | +$0.0836 |
| 03:40:00 | XRP | — | — | missing book | unavailable |
| 19:08:30 | BTC | long | −$0.5040 | fee or spread | unavailable |
| 19:08:30 | DOGE | — | — | missing book | unavailable |
| 19:08:30 | ETH | long | −$0.1344 | fee or spread | −$0.4368 |
| 19:08:30 | SOL | long | −$0.6643 | fee or spread | unavailable |
| 19:08:30 | XRP | short | −$0.0089 | fee or spread | +$0.0135 |
| 19:20:30 | BTC | — | — | missing book | unavailable |
| 19:20:30 | DOGE | — | — | missing book | unavailable |
| 19:20:30 | ETH | short | −$0.1366 | fee or spread | +$0.0916 |
| 19:20:30 | SOL | short | +$1.1450 | eligible | unavailable |
| 19:20:30 | XRP | long | +$0.0136 | eligible | −$0.0105 |

The forecast uses the price after consuming the estimated quantity, the current full spread, the adverse three-basis-point IOC cap and 1.5× fees plus drag. The diagnostic uses actual entry/deadline bid and ask, 5.9 bp fees and 3 bp extra drag per side. Ranges cover all plausible snapshots under the two-provider clock bounds. It assumes the displayed quantity can trade. No actual fill, protective fill or private return was measured. [Price and risk results](sweep_depletion_results.json)

The new native socket recorded 20,510 frames and controls and ended at its declared deadline. Inputs include original selected full ladders, receipt timestamps, clock probes and the source hash for the full recording. The independent verifier recomputes depleted volume on overlap support, the volume-weighted marginal walk, signed risk and directional endpoints. Run `python -B sweep_depletion_replay.py` and `python -B sweep_depletion_checks.py` in this directory. Adding `--raw` to the latter also checks original full local recordings. No orders were placed. [Independent verifier](sweep_depletion_checks.py)
