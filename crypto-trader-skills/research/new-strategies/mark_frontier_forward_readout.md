# Prospectively witnessed four-coin mark convergence

The two public Delta India testnet recordings were registered at 15:15:43 UTC on December 3, 2026, before the 15:25 and 15:40 slots. The decision rule, after-cost threshold, funding exclusion and ten-minute holding period were fixed in advance. Each capture allows at most one independently confirmed, timely candidate; a positive estimate elsewhere in the recording cannot qualify. Endpoint simulations require sufficient displayed depth, margin and risk checks. [Forward registration](mark_frontier_forward_protocol.md) · [Live witness](mark_frontier_forward.py) · [Independent replay and cost calculations](mark_frontier_forward_checks.py)

## Why the earlier signal abstained

The table counts seconds with a consistent direction across all four markets. Each column independently tests every possible contemporaneous quote/mark combination. “Spread covered” assumes complete mark convergence and a fixed spread. Base costs add commission and execution allowance of 8.9 bp per side; stress applies 13.35 bp per side. Adjacent seconds share market observations.

| Earlier window (UTC) | Consistent seconds | Spread covered | Base costs covered | Stress costs covered |
|---|---:|---:|---:|---:|
| 05:35 | 54 | 29 | 0 | 0 |
| 06:05 | 41 | 33 | 0 | 0 |
| 06:20 | 34 | 26 | 0 | 0 |
| 06:35 | 39 | 12 | 0 | 0 |
| 13:45, partial | 29 | 4 | 4 | 0 |

At the best morning second, the projected convergence of $0.33206 exceeded the combined $0.05850 spread, leaving $0.27356 before the $1.13387 stressed cost allowance. At 13:45:40, the corresponding amounts were $1.29474, $0.28530 and $1.08335, giving +$0.28720 at base costs and −$0.07391 under stress. These projections depend on an assumed future move to the observed mark. The interrupted 13:45 recording did not contain the ten-minute exit. Reproduce with `python -B mark_frontier_forward_checks.py --prior`. [Per-window cost components](mark_frontier_prior_costs.json.gz) · [Earlier coverage and timing checks](mark_frontier_readout.md)
