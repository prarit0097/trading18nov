# Residual transmission on previously unused four-market dates

**Two simulated baskets won, both on March 19, 2026 UTC. Consistent profitability is unverified.** Their combined gross was $10.407900, estimated fees $1.265393, execution drag $0.643420, net $8.499087, and stressed net $7.544681. The all-long comparison at those two clocks netted −$1.153829. Both wins depended on SOL reaching its 2% target. Only one target was also touched by the contemporaneous mark bar. Delta trade candles supply the modeled fills; no private execution was observed. [Frozen protocol](residual_newdays_protocol.md) · [Settlement and signal evidence](residual_newdays_results.json)

The rule combines the median-adjusted BTC and ETH trade/mark dislocations as a common pressure estimate, then subtracts each asset's own local dislocation. Exact thresholds, times, execution assumptions and source hashes were saved before fetching these blocks. The enrollment SHA-256 was `4abd5d3c1c3618a7070b4bfad63f1c642a0e3ec897bbb339f21d41a04a18f37f`. The newly acquired Delta capture SHA-256 was `224ae8690569780fcc77cada6bd4c74078a20fcc847d6939d6ded513d3474e44`. [Date exclusions](residual_newdays_enrollment.json) · [Public Delta candles](residual_newdays_capture.json.gz)

| February and March 2026 | February 16–28 | March 16–31 |
|---|---:|---:|
| Scheduled clocks | 936 | 1,152 |
| Clocks excluded because another archive used the UTC date | 72 | 144 |
| Eligible dates with at least one bar for every required stream | 0 / 12 | 14 / 14 |
| Signals | 0 | 140 |
| Rejected by planning or actual modeled opening budget | 0 | 17 |
| Unobservable entry / exit | 0 / 0 | 1 / 1 |
| Signals after suspension | 0 | 119 |
| Known completed baskets / winning baskets | 0 / 0 | 2 / 2 |
| Known settled-equity drawdown | — | $0.00 |
| Matched always-long wins | — | 1 / 2 |

Eight named prior candle archives and the early R6 series were screened by date, including warmups and BLS controls. February 28, March 27 and March 31 were excluded. Of the other 26 dates, 12 had zero four-stream-pair coverage and 14 March dates supplied the data. This establishes novelty relative to the nine named campaign sources. Other research outside this inventory may have seen those dates. Nine admissible March clocks lacked recent complete histories and 330 had inadequate prior activity. The 65 signals in the first half of the March window and 75 in the second were retained. After one XRP exit became unobservable, the block's simulated account stopped enrolling. A separate earlier XRP opening was also unobservable. The full account result and drawdown are unknown. [Replay and risk controls](residual_newdays.py)

**Underlying directional comparison.** All 140 signal timestamps had the mark at entry and ten minutes later. The proposed directions cleared estimated trading costs at 36 clocks, versus 35 for always long. Seventeen decisions won under both assignments, 19 only under the proposed directions and 18 only under always long. The win-frequency difference was +0.71 percentage points. Resampling 14 complete UTC dates gave a paired 95% interval of −7.19 to +8.99 points. Net across these hypothetical mark endpoints, before margin or brackets, was −$123.28 candidate versus −$161.31 always long. The paired per-signal net advantage had a 95% interval of −$0.46 to +$1.09. Model uncertainty, testnet activity and alternate fills can materially change the estimates. The nominal day-bootstrap lower mean of +$4.25 for settled baskets reflects just one trading date. One date gives no evidence of between-day repeatability. Neither primary period passed registration. [Day-cluster sensitivity and SOL mark ranges](residual_newdays_sensitivity.json)

The secondary verifier rebuilt all 140 decisions from truncated tapes and independently priced 8 observed legs, 140 markouts, both cost settings and budget reserves. To reproduce with the included sealed capture, run the following commands from this directory. The optional `collect` action queries the public endpoint and checks the saved capture.
```powershell
python -B residual_newdays.py score
python -B residual_newdays_verify.py
python -B residual_newdays_sensitivity.py
```
