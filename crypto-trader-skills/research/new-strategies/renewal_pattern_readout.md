# Did ETH's past profitable days identify the next four-coin trade?

**Keep this candidate out of demo admission.** Across two later, disjoint blocks, ETH produced 123 raw signals on 960 scheduled clocks. Zero passed the pre-entry rule requiring repeated positive days after costs. The filtered model therefore had zero exposure and an undefined win rate. Historical production candles could price 112 independent unfiltered baskets; 24 won, and their combined after-cost result was −$90.22. Fees and execution drag outweighed small positive combined gross P&L in both blocks.

## What came from the workbook

In the catalogue's 30-minute reference/later periods, strategy #1829 had pooled net gains of 109.41 and 56.66 USDT. ETH supplied +128.96 and +59.74, whereas BTC returned −19.54 and −3.08. The verified source applies a 3-bar smoothed 14-bar stochastic to closing prices and Bollinger conditions. One implementation detail matters: the script calls the first Bollinger return upperBB. Pine returns the basis first. Its short entry actually requires a close above the basis and K above 80. Its long entry requires a close below the lower band and K below 20. The transfer uses ETH's entry condition as a direction for four fixed-size coins and imposes its own ten-minute exits. [Catalogue source](https://github.com/fmzquant/strategies/blob/7853bb2bf262c4567ac238d3552d97f0e50cb801/%E5%8A%A8%E9%87%8F%E9%9C%87%E8%8D%A1%E8%BF%BD%E8%B8%AA%E6%AD%A2%E6%8D%9F%E7%AD%96%E7%95%A5DYNAMIC-MOMENTUM-OSCILLATOR-TRAILING-STOP-STRATEGY.md) · [Pine tuple semantics](https://www.tradingview.com/pine-script-docs/language/variable-declarations/) · [Workbook audit](catalogue_uncertainty_readout.md)

## Where the repeated-day test failed

The pre-specified training block covered September 1–15, 2025. Of its 160 raw patterns (131 short, 29 long), 159 had complete production ten-minute trade-price endpoints. Only 19 covered the modeled costs, and their total across all priced outcomes was −$312.26. In the training block itself, nine early signals would have qualified using only already-completed days; none won and they totaled −$22.82. These training observations are shown separately from the later evaluation.

| At block start | Short: profitable / measured prior dates | Mean short day ($) | Long: profitable / measured prior dates | Mean long day ($) | Later patterns retained |
|---|---:|---:|---:|---:|---:|
| Nov 11–20, 2026 | 0 / 13 | −1.7162 | 2 / 8 | −1.7646 | 0 / 53 |
| Nov 22–Dec 1, 2026 | 0 / 20 | −1.4150 | 4 / 16 | −1.1670 | 0 / 70 |

The estimator refreshed at midnight UTC using only earlier sampled dates. Each date with at least one priced observation contributed its mean for that sign. It required at least two winning dates, more than half of measurable dates profitable and a positive average across dates. No unsampled interval supplied evidence. The fixed endpoint comparison in the first later period had 11/52 positive (−$43.52) and one missing; the second had 14/61 positive (−$46.19) and nine missing. Candle opens and total minute volume model an endpoint; simultaneous displayed liquidity and actual fill prices remain unverified.

## Unfiltered baskets through the planner

Each standalone observation starts with $136.80 and three contracts per coin. Stops, limits and earlier candle gaps can change results versus simply valuing the fixed ten-minute endpoint.

| Period | Venue | Wins / priced | Additional unknown exits | Gross ($) | Fees ($) | Execution drag ($) | Net ($) | 1.5× cost net ($) |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| Nov 11–20 | Production | 11 / 52 | 0 | +0.1488 | 29.2318 | 14.8636 | −43.9466 | −65.9943 |
| Nov 11–20 | Demo | 2 / 14 | 6 | −6.2943 | 7.8585 | 3.9959 | −18.1487 | −24.0759 |
| Nov 22–Dec 1 | Production | 13 / 60 | 3 | +1.7313 | 31.8213 | 16.1803 | −46.2703 | −70.2711 |
| Nov 22–Dec 1 | Demo | 0 / 3 | 3 | −0.5001 | 1.5743 | 0.8005 | −2.8748 | −4.0622 |

On the same 52 and 60 standalone production clocks, always long lost $37.61 and $45.53; reversal lost $44.68 and $49.85. The unfiltered chronological production account closed 24 baskets with seven wins, −$20.89 net and $20.89 maximum drawdown in the first period. In the second, five of 21 known closes won (−$13.78); a further unpriced exit suspended the account. Demo terminal P&L was unknown in both blocks. In contrast, the repeated-day filter opened no modeled positions in either holdout and finished at its original simulated cash on both venues.

## Validation

The independent checker rebuilt all 1,680 clock decisions using decimal arithmetic and the squared band inequality, separately pooled previous dates, and revalued four-coin endpoint fees. It checked eight venue/period/policy paths and 16 chronological controls, with 2,360 price, fee, risk or missing-outcome leg reconstructions across those comparisons. No exchange orders were sent. The 2026 dates had appeared in unrelated research, and results do not establish a future win probability. [Frozen protocol](renewal_pattern_protocol.md) · [Portable inputs](renewal_pattern_inputs.json.gz) · [Results](renewal_pattern_results.json.gz) · [Independent verifier](renewal_pattern_checks.py)

