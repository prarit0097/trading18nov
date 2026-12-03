# Does a persistent or alternating sequence of broad-market moves survive costs?

**The walk-forward cost gate admitted zero of 2,160 held-out clocks.** Fifty-three had a statistically unusual ordering of moves under the registered runs test. The most favorable forecast still fell $1.67 short of stressed costs in October and $1.37 short in November. No protected trade or strategy win rate was observed. [Registered dates, direction rules and costs](market_runs_protocol.md) · [Per-clock results and day-weighted estimates](market_runs_results.json.gz)

The model conditioned on the number of up and down moves in 24 consecutive five-minute observations of four native testnet mark prices. It followed the last direction when there were unusually few runs and inverted it when there were unusually many. The training bank began with August 1–15. In October and November it expanded after each complete UTC date, with each date given equal weight. The five-minute embargo excluded the latest bar. No thresholds changed between months.

| Held-out dates, 2026 | Regime | Unusual clocks | Net wins before applying the cost gate | Candidate gross USD | Candidate net USD | Candidate stressed net USD | Reverse net USD | Long net USD |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| October 1–15 | Alternating | 19 | 3/19 | −4.96 | −28.12 | −39.69 | −18.20 | −11.00 |
| October 1–15 | Persistent | 11 | 0/11 | +3.14 | −9.95 | −16.49 | −16.22 | −12.96 |
| November 1–15 | Alternating | 18 | 2/18 | +2.08 | −16.15 | −25.27 | −20.31 | −15.52 |
| November 1–15 | Persistent | 5 | 0/5 | −0.14 | −5.17 | −7.69 | −4.89 | −5.74 |

The table is a direction diagnostic that applies three-contract quantities to ten-minute **mark-open** changes on the same clocks. The two held-out periods together produced $0.11 gross, $39.44 commission, $20.06 execution allowance, **−$59.39 net** and −$89.14 under stressed costs. Five of 53 hypothetical baskets covered costs. Every clock failed the operational cost requirement, so this total does not represent the simulated account or an exchange fill. The simulated account stayed flat. The small sample and previously examined historical dates provide insufficient evidence of an after-cost edge.

The independent audit reconstructed all 3,240 scheduled historical classifications and admissions, including training. It computed the exact distribution using a separate recursion and verified past-date-only forecasts. The portable historical result SHA-256 is `3fb21f1950a49b6678d97bb236760afbe94de7a6a2f9fe9adb81bd8b11c05811`. [Independent historical audit](market_runs_history_audit.py) · [Forward witness and endpoint audit](market_runs_forward_audit.py)

## Two prospectively observed clocks

The December 3 rule observed ordinary runs at both registered decisions. Each classification was sealed at least 103 seconds before its prospective entry. The ten-minute interval ended with all four entry/deadline mark pairs observable at both clocks. Neither decision proposed a direction, so there is no trade return or win rate for these observations.

| Entry UTC | Native five-minute input candles | Verified margin before entry | Entry/deadline mark pairs | Admitted baskets |
|---|---:|---:|---:|---:|
| 19:15 | 100 | 103.440 s | 4/4 | 0 |
| 19:35 | 100 | 103.775 s | 4/4 | 0 |

The verifier reconstructs the decisions from the original HTTP bodies, cross-checks the saved times against two clock providers and validates that the endpoint bars had closed before acquisition. Both defined observation windows are complete. Reproduce each result by passing its epoch to `python -B market_runs_forward_audit.py`. [19:15 UTC result, epoch 1796325300](market_runs_forward_1796325300.json.gz) · [19:35 UTC result, epoch 1796326500](market_runs_forward_1796326500.json.gz) · [19:15 original response bodies](market_runs_forward_1796325300_http.json.gz) · [19:35 original response bodies](market_runs_forward_1796326500_http.json.gz)
