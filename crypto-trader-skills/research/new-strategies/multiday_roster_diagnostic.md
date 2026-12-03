# Could the same four markets stay observable through the ten-minute window?

Five of 122 nearby seconds supported the same signed four-coin roster at decision, entry and exit in the December 3 public Delta testnet recording. All five used the deterministic long-first combination of DOGEUSD, ETHUSD, SOLUSD and XRPUSD. Neither original entry second produced a feasible roster. This diagnostic uses previously observed data and cannot establish what a strategy would have selected in real time.

| Original clock, UTC | Nearby seconds | Four-coin roster at decision | Rejected at locked entry | Exit missing / vetoed | Complete through exit |
|---|---:|---:|---:|---:|---:|
| 20:00:33 | 61 | 17 | 14 | 2 / 0 | 1 |
| 20:18:33 | 61 | 24 | 11 | 8 / 1 | 4 |

The complete entry seconds were **20:00:34, 20:18:29, 20:18:30, 20:18:44 and 20:18:45 UTC**. The last four observations overlap almost entirely. Combined five-times modeled margin was $54.09–$55.40, with $5.38–$5.46 combined planned loss. The model used three contracts per coin. It checked the original price constraints at entry and opposite-side depth at the ten-minute deadline. It estimated no quote return, no bracket path, no fills and no P&L.

Both fixed neighborhoods span original entry ±30 seconds. Each derived clock used the newest already recorded *causal* proof, with the original drift allowance. Older proofs were permitted for this diagnosis. The multi-date live protocol still requires fresh probes and pre-entry seals. The recorder stopped before a usable exit watermark for 17 second-neighborhood clocks. Six had passed entry and therefore reach the missing-exit denominator in the table. Cases failing earlier remain in their first decisive stage.

The two windows share a single day's public feed. None of these off-grid snapshots replaces a registered decision or counts toward prospective readiness. Some feasible seconds were just one or a few seconds from periods without an eligible roster. Keep the existing schedule and matched controls, since changing the schedule from these retrospective observations would give an optimistic comparison.

The portable result uses the independently archived 30,707-record tape. A separate calculation rebuilt the 150 coin/channel snapshots behind the five apparent completions and reproduced both opening budget checks, the frozen price caps, and the opposite-side deadline book validation. [Replay and independent checks](multiday_roster_diagnostic.py) · [All 122 label records](multiday_roster_diagnostic.json.gz) · [Frozen future quote test](multiday_quotes_protocol.md)
