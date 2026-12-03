# Market-runs replay before prospective results

The registered rule had **53 directional signals in 2,160 evaluation clocks**. All 53 forecast less gross movement than the stressed execution cost. None entered even the protected historical trade model.

| Evaluation | Alternation | Persistence | Cleared cost gate | Candidate mark P&L after model costs | Reverse | Always long |
|---|---:|---:|---:|---:|---:|---:|
| October 1–15 | 19 | 11 | 0 | −$38.06 | −$34.41 | −$23.96 |
| November 1–15 | 18 | 5 | 0 | −$21.33 | −$25.20 | −$21.26 |

The P&L columns are directional diagnostics using all 53 signal timestamps and native mark-open changes. They assume three contracts on each of four markets, 5.9 bp fees and 3 bp execution allowance per side. They are not evidence of executable fills, stop outcomes, or account P&L. The first evaluation window had negative gross movement of $1.83. The second had $1.94 gross movement before costs. The 1.5× stress estimates were −$56.18 and −$32.96.

A separate rational-arithmetic verification reconstructed each five-minute input and market return, counted sign paths with a prefix recursion, and rebuilt prior-day forecasts rather than using the stored coefficients. It matched all 3,240 clock-level classifications and gates including the August development set, and all per-event mark calculations for three directions. The before-entry forward witnesses remain separate.

[Registration](market_runs_protocol.md) · [Historical results](market_runs_results.json.gz) · [Independent verifier](market_runs_history_audit.py)
