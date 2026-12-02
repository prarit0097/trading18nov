# What happened in the ten minutes after the 170 signals?

The signed basket rose on 96 of 170 clocks (56.5%), but only 54 (31.8%) moved far enough to cover the registered cost allowance. Its average gross move was −0.37 basis points. The average move after the allowance was −18.18 basis points. An always-long basket measured at exactly the same times had a stronger average gross move of +5.84 basis points and also fell short of the allowance.

| Directions at the same 170 clocks | Positive gross moves | Gross moves above allowance | Mean gross, bp | Mean after allowance, bp |
|---|---:|---:|---:|---:|
| Frozen signal | 96 | 54 | −0.37 | −18.18 |
| Always long | 103 | 59 | +5.84 | −11.96 |
| Reverse every signal direction | 74 | 47 | +0.37 | −17.43 |

| UTC block in 2024 | Signals / UTC dates | Intervals overlapping prior signal | Positive signal / above allowance | Mean signal gross / after allowance, bp |
|---|---:|---:|---:|---:|
| April 1–15 | 113 / 12 | 65 | 59 / 36 | −4.17 / −21.98 |
| May 1–15 | 38 / 9 | 23 | 25 / 12 | +9.04 / −8.76 |
| June 1–15 | 19 / 5 | 11 | 12 / 6 | +3.41 / −14.39 |

Both prices were available for every leg at all 170 clocks. For each asset we used the Binance USD-M candle open at the scheduled decision and the candle open exactly ten minutes later. Each base quantity stays fixed across both endpoints and across all three direction methods. The basket move is the sum of signed price differences times those quantities, divided by that clock's initial basket notional. The allowance applies 5.9 basis points of fee plus 3 basis points of drag on both starting and ending notionals. Table means give each clock equal weight. These are observed historical candle moves with an illustrative cost threshold. They do not model fills, spreads at the decision instant, stop/target touches, or actual account P&L. [Official price source](https://data.binance.vision/?prefix=data/futures/um/monthly/klines/)

The detector chose all-long directions on 136 clocks. Among the 34 where it differed, it beat always-long 15 times and trailed 19 times. The 170 observations span 26 dates, and 99 intervals overlap the previous observation. They cannot support a 170-independent-trade win-rate estimate. Neither the signal nor its reversal showed a positive mean after the allowance on these dates. The [registered test](round10proxy-report.md) admitted zero baskets under its budget.

The [independent offline verifier](round10proxy-markouts.py) reconstructs the signals from checksummed archives and emits [all matched observations and block summaries](round10proxy-markouts.json). Run it with the existing cache using the arguments `--cache F:/Trade-research-scratch/round10proxy --out research/new-strategies/round10proxy-markouts.json`.
