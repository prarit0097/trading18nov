# Prospectively witnessed four-coin mark convergence

The two public Delta India testnet recordings were registered at 15:15:43 UTC on December 3, 2026, before the 15:25 and 15:40 slots. The decision rule, after-cost threshold, funding exclusion and ten-minute holding period were fixed in advance. Each capture allows at most one independently confirmed, timely candidate; a positive estimate elsewhere in the recording cannot qualify. Endpoint simulations require sufficient displayed depth, margin and risk checks. [Forward registration](mark_frontier_forward_protocol.md) · [Live witness](mark_frontier_forward.py) · [Independent replay and cost calculations](mark_frontier_forward_checks.py)

## 15:25 prospective observation

The first allowable second, 15:25:25 UTC, produced long BTC, long ETH, short SOL and long XRP. The decision was saved and time-verified before the 15:25:35 simulated entry. Projected stressed room was +$2.1420 at decision and +$2.3972 at entry. The actual ten-minute change between displayed executable sides instead produced a modeled **−$4.3107 after base costs or −$4.6803 under stress**. The all-long comparison on those same quotes produced +$1.0113 base or +$0.6417 stressed. The reversed signs produced +$0.1346 base or −$0.2351 stressed. The first entry's margin was $83.7033 and planned basket loss $7.2293. These amounts use displayed endpoints. Intraperiod brackets, queue priority and actual exchange fills were outside this test's measured outcomes. [Verified result](mark_frontier_forward_1796311500_results.json.gz)

All 621 seconds agreed with an independent replay of 29,913 native packets. All 20 potential decision seconds had durable, calibrated, before-entry witnesses. Of 55 joint book-and-mark seconds, 48 had four consistent directions. All 48 had positive stressed room but only six fit the planned full hold, and the registered first-only rule selected one. At its decision BTC contributed +$2.8319 stressed room while ETH, SOL and XRP together contributed −$0.6899. The apparent four-coin edge depended on a single BTC mark-to-quote gap. The sealed source SHA-256 is `c2b364eaa9f0f7fd45ca84d04e71289422097584999904c2bae40ddf85b1d453`. [Public market and live-witness evidence](mark_frontier_forward_1796311500_public.json.gz)

## 15:40 observation interrupted by the owner

The recorder and its launcher were stopped and their termination verified at 15:40:52 UTC. The portable checkpoint contains 3,739 consecutive original packets through 15:40:52.280, including 3,456 books, 173 marks, 108 public trades and two control messages. All 20 scheduled live decision receipts were saved. Eleven recorded a positive estimate; the first, at 15:40:25, reported long BTC, short ETH, long SOL, short XRP and +$4.1180 projected stressed room. This checkpoint preserves the live observations. The ten-minute exit falls after the pause, its outcome is unknown, and this window contributes zero settled observations. Raw sequence, individual chunk hashes and the reopened saved checkpoint match. [Pause manifest](mark_frontier_forward_1796312400_pause.json) · [Public partial archive and live receipts](mark_frontier_forward_1796312400_partial.json.gz)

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
