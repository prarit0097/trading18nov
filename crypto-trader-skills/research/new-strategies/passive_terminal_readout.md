# Did the passive quotes trade through in all four markets?

**No complete four-coin entry was observable.** Two rules had four eligible quotes at both decision and placement on the same December 2, 2026 clock at 19:40 UTC. For each rule, all four assets stayed below three observed contracts strictly through the limit during the placement window. A four-coin exit, win rate and realized P&L are therefore unavailable. [Verified windows](passive_terminal_results.json)

| Frozen rule | Distinct clocks | Eligible individual windows | Three contracts through | Four-coin placements | Four-coin print confirmations |
|---|---:|---:|---:|---:|---:|
| Peer dip bid | 36 | 16 | 1 | 1 | 0 |
| Wick supply offer | 36 | 14 | 0 | 0 | 0 |
| Volume-node recoil | 36 | 30 | 0 | 1 | 0 |

The v1 observer recorded four clocks and v2 recorded 32, with zero overlapping decision clocks. Only v2 recorded eligible individual placements. The first terminated tape supported 39 rule/leg windows and the second supported 21. All 60 had complete observed trade-subscription coverage; six duplicate quote terms across rules left 54 distinct physical proposals. Across every enrolled placement, the only threshold-crossing observation was an ETH peer-dip buy proposal at 20:05 UTC. Its limit was $1,675.65 and one qualifying opposite-aggressor print accounted for 26 contracts. The conditional ten-minute deadline bid was $1,677.35 with 1,503 displayed contracts. These public values describe one isolated leg. A private order, fill, queue position or closed basket cannot be inferred. The public trades channel has no exchange sequence proving exhaustive market coverage. [Strict public-print rule](passive_print_audit.py)

The audit verified 39 finalized chunks and their decompressed hashes, volume, direction, tick penetration, activation/expiry boundaries and clock identity. An independent raw-event recount reconstructed all 60 complete windows, including the conditional bid. Run `python -B passive_terminal.py --root <capture-directory>` and `python -B passive_terminal_verify.py --root <capture-directory>` against the two original tape directories and R3 observer databases. [Replay](passive_terminal.py) · [Raw-event verification](passive_terminal_verify.py)
