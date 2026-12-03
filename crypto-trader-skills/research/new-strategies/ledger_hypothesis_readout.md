# Did the demo ledger's profitable and losing directions persist?

**The fixed rule failed its chronological comparison.** The sole qualifying ten-minute window produced a positive net mark-price estimate of $1.45. Always long earned $1.71 on the same prices and cost assumptions. The subsequent seven-day block produced no qualifying window. There were zero orders or fills. A repeatable win rate is unknown. [Frozen protocol](ledger_hypothesis_protocol.md) · [Full results](ledger_hypothesis_results.json)

The test derived directions from 209 verified, three-contract, all-long Delta demo trades. BTC grossed +$0.477, ETH +$0.7545, SOL −$3.03 and XRP −$0.0885 before fees. The rule therefore took BTC/ETH long and SOL/XRP short whenever the basket had exceeded stressed costs in two of its past three ten-minute intervals, including the latest. BTC's training gross switched sign between the first 104 and last 105 closes, from +$0.6195 to −$0.1425. SOL and XRP remained gross-negative in both halves. The ledger's last exit was November 19 at 14:06:22 UTC. All test dates followed that exit. [Workbook aggregates, split and source hashes](ledger_hypothesis_registration.json)

| 2026 test dates, UTC | Scheduled | Four active preceding candles and complete histories | Signals passing standalone risk/margin | Positive net endpoints | Gross USD | Estimated fees USD | Extra execution cost USD | Net USD | Net at 1.5× costs USD |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| November 20–25 | 432 | 340 | 1 | 1 | 2.2853 | 0.5512 | 0.2803 | 1.4538 | 1.0380 |
| November 26–December 2 | 504 | 392 | 0 | — | — | — | — | — | — |

The signal at November 23 14:20 UTC was the only one among 732 clocks with usable recent history. Over the other 731, the same direction vector cleared costs only 12 times. On the signal clock both this basket and the always-long basket cleared costs. The former earned $0.2612 less. The reverse vector's markout was −$3.1169. With only one contributing date, a date bootstrap cannot establish whether the difference repeats. The $136.80 stand-alone margin check admitted the observed signal. It did not measure live exchange capacity.

The public capture contains five-minute Delta demo mark and trade candles. Four prospective signs are applied only to future mark opens, with three contract units per coin. There is no observed order-book spread, exchange execution, bracket trajectory, funding posting, or account trade in these estimates. A separate verifier enumerated all 936 clocks and independently recovered the one trigger, its necessary completed prices and all three net and stressed comparisons. [Market input](ledger_hypothesis_market.json.gz) · [Independent check](ledger_hypothesis_checks.py)

From this directory run `python -B ledger_hypothesis.py score` and `python -B ledger_hypothesis_checks.py`. The `register` command uses the bundled workbook reader to reconcile the original demo workbook, and `collect` checks the archived public candles against the endpoint.
