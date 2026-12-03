# Ten-minute directional transfer across all 15 original source families

**None of the 15 sources clears the registered native-demo model test.** All 15 original Pine strategies ran successfully on their eligible source markets in both subsequent periods. Among the 30 source/window combinations, 29 had measurable opportunities. All 29 lost after the 1.5× cost assumption, on both the demo and production price references. BTC-only source 2931 issued no eligible offer in the first window. No account orders were sent.

The 15 IDs were the complete set of distinct previously open-lot strategies that passed the adverse terminal-mark screen in both original windows. We retained their exact entry direction, broker-calculated entry time, source candles, market and native code or checked migration, then replaced original size and exit with the same three-contract, ten-minute comparison. Each new entry occurs one minute after its source fill candle has fully closed. Different entries can coincide, overlap and involve the same underlying; this experiment measures the information in their direction, not the return of a financed joint portfolio.

## Fixed-date results

The first period was November 12–18 and the second November 28–December 2, 2026, inclusive UTC. They do not overlap the separate rule 802 transfer panels or the workbook selection windows. Other research used some of the same market dates, so this is still retrospective today. Original source replay had seven days of warm-up per block. Dates, pricing, stress, exclusion criteria and the 15-source multiplicity adjustment were frozen before retrieving or scoring either panel.

| Venue and window | Priced / offers | Net wins | Gross USD | Fees USD | Execution allowance USD | Net USD | Stressed net USD | Matched reverse net USD |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Demo, November 12–18 | 436 / 495 | 118 | −4.66 | 61.02 | 31.03 | −96.71 | −142.73 | −87.38 |
| Demo, November 28–December 2 | 302 / 375 | 67 | +7.67 | 40.48 | 20.58 | −53.40 | −83.93 | −68.74 |
| Production, November 12–18 | 495 / 495 | 120 | −7.22 | 65.40 | 33.25 | −105.88 | −155.21 | −91.43 |
| Production, November 28–December 2 | 375 / 375 | 83 | +10.36 | 45.9985 | 23.39 | −59.03 | −93.72 | −79.75 |

Totals sum strategy-level observations. The 738 native demo observations represent 573 distinct market/clock combinations, and the 870 production observations represent 678. They cannot be interpreted as independent trades or as portfolio P&L. The demo had 78 missing or undersized entry candles and 54 missing or undersized deadline candles; these carry unknown returns. Both venues were evaluated in USD. ID 5233 supplied original Binance ETHUSDT entry directions, with Delta ETHUSD prices used at the same UTC clocks. No conversion or pooling of original USDT P&L was performed.

The 29 measurable native cells included 15 with positive gross movement and just two with positive baseline after-cost net. Production also had 15 with positive gross movement, and only one positive baseline result. At stressed charges none remained positive. The second block's original signs beat their matched reverse before and after baseline costs in aggregate, but the direction difference was too small to pay costs. Across all 15 families, the smallest one-sided positive-day sign-test p-value was 0.171875 (demo) and 0.032715 (production). The corresponding minimum adjusted p-values were 1.0 and 0.490723. These are descriptive tests after a large original catalogue screen with shared market days.

## Every original family

The table gives priced sample count and stressed net USD in chronological order on native demo and production reference tapes. It describes which original entry and exit features the ten-minute substitution discards. It does not identify a causal source of the original strategy's profitability.

| ID | Original mechanism | Native count | Native stressed net | Production count | Production stressed net |
|---:|---|---:|---:|---:|---:|
| 802 | RSI reversals with stop logic | 12 / 13 | -1.06 / -2.67 | 13 / 16 | -0.91 / -2.77 |
| 1961 | Dual RSI with separate initial and averaging-limit entries | 25 / 14 | -8.41 / -1.32 | 28 / 18 | -9.14 / -3.71 |
| 2078 | Moving-average breakout with a price stop and target | 35 / 18 | -9.97 / -5.69 | 41 / 23 | -13.56 / -7.40 |
| 2931 | TFO/ATR trend consensus with explicit closing/stop orders | 0 / 11 | unknown / -7.17 | 0 / 11 | unknown / -4.82 |
| 4122 | Bollinger stop entries linked by a one-cancels-all group | 20 / 14 | -5.49 / -4.64 | 20 / 16 | -5.20 / -4.98 |
| 4181 | Combined indicators with band-based exits | 34 / 33 | -10.71 / -7.00 | 39 / 38 | -11.62 / -8.08 |
| 4530 | Stochastic long/short switching and signal exits | 11 / 15 | -4.68 / -2.52 | 13 / 20 | -4.88 / -5.03 |
| 4785 | Multiple staged fills and price-dependent limit exits | 39 / 17 | -19.52 / -7.85 | 40 / 23 | -19.59 / -8.83 |
| 4828 | Wave reversal with distinct resting entry levels and quantities | 74 / 30 | -23.20 / -7.35 | 79 / 38 | -26.88 / -9.40 |
| 4994 | Moving-average signals with trailing exits | 44 / 37 | -16.96 / -15.82 | 53 / 44 | -18.65 / -13.24 |
| 5068 | Percentage moving-average reversals | 20 / 7 | -6.38 / -2.37 | 22 / 12 | -6.02 / -3.14 |
| 5233 | Four directional triggers, each adding a fixed ETH unit | 62 / 44 | -7.69 / -6.46 | 76 / 59 | -8.96 / -8.06 |
| 5364 | Supertrend direction with staged percentage take-profits | 19 / 21 | -7.90 / -5.44 | 23 / 26 | -7.94 / -6.30 |
| 5392 | Long moving-average breakout with separate target and stop | 13 / 20 | -5.98 / -5.63 | 19 / 23 | -6.87 / -6.02 |
| 5710 | RSI/Bollinger breakout with asymmetric target and stop | 28 / 8 | -14.77 / -2.02 | 29 / 8 | -14.98 / -1.96 |

## What was verified

The observer recorded entry timestamps and signed sizes from every closed and final open lot. A successful source segment had to pass the original checks on traded candles, broker commission and realized lot economics. The 918 eligible in-window source-lot rows became 872 distinct candidate clocks after combining duplicated or split lots. Two conflicting clocks were excluded, leaving 870 opportunities. Resting orders without a source fill did not enter this universe. The separate volume test required three Delta contracts at both exact endpoints. Both matched directions had to pass the fee-inclusive risk and margin calculations at the modeled entry price. The 1% stop used for admission was not an executed stop in this exact-duration measurement. It cannot establish a realized maximum loss.

The independent verifier reconstructed every signed opportunity from the portable native entry ledgers, checked both sides' dollar risk, price and fee arithmetic on all 1,608 priced occurrences across the two venues, rebuilt the UTC daily differences and reproduced the multiplicity adjustment. This is a per-asset directional transfer diagnostic. The original strategies' size, pyramiding, passive fill advantage, partial exits, stop behavior and multi-day holding periods may still matter to their original standalone results. No four-leg fill, private account result or qualified execution candidate follows from this comparison.

[Preregistered rule](openlot_census_protocol.md) · [Original source receipts](openlot_census_source_receipts.json.gz) · [Original source-lot timestamps](openlot_census_entries.json.gz) · [Public price inputs](openlot_census_prices.json.gz) · [Per-event candidate and matched reverse outcomes](openlot_census_results.json.gz) · [Independent checks](openlot_census_checks.py)
