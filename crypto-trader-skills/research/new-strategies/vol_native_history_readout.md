# Does the native volatility signal pay for the trade?

The latest-move directions produced 22 net wins in 127 settled, independently funded production-market simulations across three ten-day periods. Gross P&L was +$0.10. After modeled commission and execution costs, the same baskets lost $102.76. August alone had positive base-case P&L, and it turned negative at 1.5 times costs. The results do not support using these directions for account trading.

All amounts below are USD. Each offer contains three contracts of each of BTC, ETH, SOL and XRP. The native testnet gate and its signs are identical on both execution venues. Each independently funded offer starts with $136.80. In a chronological account, earlier outcomes affect margin and daily loss capacity.

| 2026 UTC dates | Scheduled | Missing bars | Volume below 3 | Gate declined | Gate selected | Selected with flat leg | Directional offers |
|---|---:|---:|---:|---:|---:|---:|---:|
| July 11–20 | 720 | 21 | 650 | 22 | 27 | 7 | 20 |
| August 11–20 | 720 | 7 | 641 | 48 | 24 | 1 | 23 |
| November 22–December 1 | 720 | 10 | 521 | 85 | 104 | 9 | 95 |

### Independent offers

| Period | Price paths | Known settlements / offers | Net wins | Gross | Commission | Execution allowance | Net | Net at 1.5× costs |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| July | Demo | 3/20 | 0 | 1.92 | 1.72 | 0.88 | −0.68 | −1.98 |
| August | Demo | 3/23 | 2 | 8.30 | 1.85 | 0.94 | +5.50 | +4.11 |
| November | Demo | 18/95 | 4 | −2.16 | 9.42 | 4.79 | −16.36 | −23.47 |
| July | Production | 20/20 | 2 | 2.86 | 11.47 | 5.83 | −14.44 | −23.10 |
| August | Production | 12/23 | 5 | 14.27 | 7.13 | 3.62 | +3.52 | −1.86 |
| November | Production | 95/95 | 15 | −17.03 | 49.59 | 25.22 | −91.84 | −129.24 |

Production had 11 standalone margin/risk planning vetoes in August. Among its 95 November settlements, always-long won 23 and reverse won 24, compared with the candidate's 15. The candidate lost $9.47 more than always-long and $34.83 more than reverse on these same clocks. In July the candidate exceeded these two controls by $7.48 and $5.73. In August it exceeded them by $1.56 and $28.22. Relative gains in July and August provide little evidence that the original directions repeat across periods.

### Chronological accounts

| Period | Production settled / offers | Wins | Terminal net | Terminal max drawdown | Stress on same sized paths | Demo settlements before unresolved exit |
|---|---:|---:|---:|---:|---:|---:|
| July | 19/20 | 2 | −13.93 | 13.93 | −22.15 | 2 |
| August | 13/23 | 5 | +1.44 | 8.47 | −4.43 | 0 |
| November | 29/95 | 3 | −32.71 | 32.71 | −44.10 | 1 |

Every demo account encountered an entered basket whose exit could not be established and suspended subsequent entries. The final demo net and drawdown are unknown for each period. Demo standalone settled only 24 of 138, with six net wins. The 61 chronological production settlements are modeled across three separate account resets. The stressed results reprice costs on the base-case decisions and sizes, without rerunning admissions at a lower stressed cash balance.

### Evidence and boundaries

The prior results had already used these dates. This is a frozen reconstruction on known historical periods. It answers how the original native gate, signs, affordability checks and protected path work together. Historical bars do not establish the original information-arrival time, contemporaneous order-book depth, sub-minute execution or an actual account result. The 127 production observations share coins, regimes and overlapping feature windows. The observed win fraction is descriptive.

The CSV contains 48 portfolio rows including the reverse, matched always-long and always-long on all selected clocks including flats. Empty monetary cells indicate unavailable estimates. The result archive contains each decision, leg exit and matched comparison. Replay from this directory with Python using `vol_native_history.py`, then `vol_native_history_checks.py`, then `vol_native_history_export.py`. Pass `--raw` to the checker to additionally compare archived original source responses for the 5-minute features and production minute data where the local cache is available. Independent replay verified all 2,160 classifications, six venue-period evaluations, each portfolio decision and each paired outcome. Result archive SHA-256 is `e306b69609a1fa3b0c2f5fe0efdba108c41560fe9fb188c638304de97976b145`.
