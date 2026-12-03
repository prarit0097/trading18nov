# R6 on production prices at the same historical signal times

All 62 originally selected R6 signals could be priced as standalone baskets on Delta India production candles. The four-coin rule earned **+$8.11 gross** and lost **$40.88 after $32.48 in fees and $16.52 in estimated execution drag**. There were 21 net winners (33.9%). Stressing costs to 1.5× increased the loss to $65.38. These figures include the 48 clocks that had no complete corresponding testnet basket.

| Matched-time policy or session | Production winners / standalone baskets | Net USD |
|---|---:|---:|
| Original R6 sides | 21/62 | −40.8809 |
| Reverse all R6 sides | 17/62 | −55.0552 |
| Always long | 24/62 | −68.2654 |
| R6 original, London subset | 6/14 | −3.1611 |
| R6 original, New York subset | 15/48 | −37.7197 |

In chronological order, each policy started with $136.80 and could own a single basket. R6 completed **37 baskets**, with 13 winners, +$6.09 gross, **−$23.16 net**, −$37.79 under stress and $23.84 maximum drawdown. It passed over 20 signals while a prior basket was open and vetoed five more at planning. The reverse and all-long accounts completed 30 and 15 baskets respectively, ending at −$25.96 and −$33.02 net. Their different admissions make terminal comparisons different from matched-time comparisons. The compressed results also list the common completed chronological clocks and their paired dollar returns.

On the **14 clocks where both venues had a complete independent modeled R6 basket**, production lost $11.36 with 5 winners and testnet lost $12.42 with 4 winners. Of the 62 testnet signals, 26 had an inactive prior trade minute, 13 lacked three contracts at entry, and nine admitted baskets lacked a verified exit price. The first testnet admission had an unknown exit. Its chronological model suspended the remaining 61 signals. A terminal account return cannot be determined for that path. The 62 production mark-to-mark endpoints independently yielded 18 winners and −$39.99 net after estimated costs.

The original 504-clock study selected these 62 signals using historical testnet activity and lagged Binance data. Production prices assess how this *same selection* behaved. The test cannot establish a live publication delay, full book depth, actual fills, or independent performance of a production-generated signal. The model uses minute-wide volume to support opening prices retrospectively. A next decision exactly at a prior exit-evidence clock reuses capital under the registered optimistic boundary convention.

The independent verifier checked all 62 original timestamps and signed baskets, 96 original production responses containing the required 495 distinct one-minute timestamps, and both venues' three policies, controls, fees, overlap skips, unknown exposure and drawdowns. Portable replay uses `python -B r6_session_transport.py` and `python -B r6_session_transport_checks.py --portable`. Omit `--portable` for the original source-cache check. No account orders were submitted. [Frozen comparison](r6_session_transport_protocol.md) · [Results](r6_session_transport_results.json.gz)
