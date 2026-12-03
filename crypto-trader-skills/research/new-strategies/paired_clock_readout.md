# Does a fresher clock bound recover usable native quotes?

Fresh calibration gave 10/12 feasible four-coin observations at seconds 3/4 and 6/18 at seconds 0/1/2. The aging calibration gave 0/12 and 0/18, respectively. Fresh bounds found qualifying seconds at phases 3/4 in 3 of three blocks. **The registered within-session benchmark passed. A separate prospective strategy-signal experiment at these phases is justified as an operational next test.**

| Block | UTC second modulo 5 | Scheduled | Fresh pass / measured | Aging pass / measured | Fresh only | Aging only | Both pass | Both fail | Unavailable pair |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | 3/4 | 4 | 4/4 | 0/4 | 4 | 0 | 0 | 0 | 0 |
| 1 | 0/1/2 | 6 | 2/6 | 0/6 | 2 | 0 | 0 | 4 | 0 |
| 2 | 3/4 | 4 | 4/4 | 0/4 | 4 | 0 | 0 | 0 | 0 |
| 2 | 0/1/2 | 6 | 2/6 | 0/6 | 2 | 0 | 0 | 4 | 0 |
| 3 | 3/4 | 4 | 2/4 | 0/4 | 2 | 0 | 0 | 2 | 0 |
| 3 | 0/1/2 | 6 | 2/6 | 0/6 | 2 | 0 | 0 | 4 | 0 |
| all | 3/4 | 12 | 10/12 | 0/12 | 10 | 0 | 0 | 2 | 0 |
| all | 0/1/2 | 18 | 6/18 | 0/18 | 6 | 0 | 0 | 12 | 0 |

The one aging probe was 209.9–818.9 s old at the sampled clocks. The new per-observation probes were 7.9–7.9 s old. Both methods used the same recorded book and mark stream, two clock providers, identical 500 ppm padding, three-second exchange-age threshold and the same portfolio checks. All 30 observations were scheduled 21 seconds apart. They are repeated views of one testnet session. [Precommitted protocol](paired_clock_protocol.md)

## Where the evidence failed

| Bound | Channel | Coin observations | Packet observed | Passed full clock/market checks | Publication before callback unproven | Exchange update older than 3s | Exchange update in future |
|---|---|---:|---:|---:|---:|---:|---:|
| fresh | books | 150 | 150 | 98 | 0 | 52 | 0 |
| fresh | marks | 150 | 150 | 150 | 0 | 0 | 0 |
| aging | books | 150 | 150 | 0 | 150 | 55 | 7 |
| aging | marks | 150 | 150 | 1 | 149 | 0 | 15 |

Failure counts can overlap. In 130 coin-channel observations the new bound established publication-before-receipt using exactly the same possible latest frames that failed that proof under the aging bound. In another 169 it restored that proof while changing which latest frames were plausible. A fresh probe cannot change the exchange's original update time. A valid mark and book still need three contracts of depth per side, a spread at most 30 bp, appropriate tick-rounded entry caps, a mark strictly inside the cap-based bracket, and four feasible legs within the original margin and loss budgets. Across all phases, the fixed BTC/ETH/SOL/XRP roster passed 0/30 fresh and 0/30 aging-clock checks. No directional signal, private fill, P&L or order was involved.

The independent audit uses the raw NTP wire replies, native time stamps, every admissible book and mark, and a separate signed budget calculation. The recorder ended after 11,310 records. Run `python -B paired_clock.py` and `python -B paired_clock_checks.py` for the offline replay. Source and clock input SHA-256 values are `cd08097f9e721d9f470ba438bf305c03e0a72f00b554109922737b0cb9a41f70` and `efc7099a7270c86bfc68d435a13e4f58a143b94a765e47139b594abb8b7b7389`. [Full native tape](paired_clock_wire.jsonl.gz) · [Original clock evidence](paired_clock_inputs.json.gz) · [Results](paired_clock_results.json.gz)
