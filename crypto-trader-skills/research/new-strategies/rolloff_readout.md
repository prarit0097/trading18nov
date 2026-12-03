# A forecast of the indicator did not pay for the trade

The flat-price forecast correctly anticipated the direction of **7 of its 8 predicted moving-average crosses**. Six corresponding four-coin baskets could be priced in the public production-market model. All six lost after fees and execution allowance. A seventh offered basket had an unresolved exit; the eighth lacked planning-minute activity. Public demo prices supported no basket entry. This experiment provides no reason to arm the strategy.

Catalogue family 2078 uses the closing price and two simple moving averages on 15-minute candles. When the oldest observations drop out of the 14- and 50-bar averages, a cross can occur even if the price stays still. We used the last completed BTC candle five minutes before the planned entry to ask whether this would happen at the **next** source close, ten minutes after entry. Predicting this indicator transition does not forecast the size of a tradable price move. When we required the prediction to survive a 26.7 bp adverse price move, the registered rule offered no trades. [Source strategy](https://www.fmz.com/strategy/446764) · [Frozen rule](rolloff_protocol.md)

| BTC source observations (UTC) | July 12–20, 2026 | November 23–December 1, 2026 |
|---|---:|---:|
| Registered clocks | 648 | 648 |
| Missing a complete 50-candle active source history | 119 | 0 |
| Priced source, no flat-price forecast | 525 | 644 |
| Forecasts without the distance requirement | 4 | 4 |
| Subsequent cross matched the predicted direction | 4 | 3 |
| Actual crosses at all source-qualified clocks | 67 | 55 |
| Future source close unknown at a source-qualified clock | 2 | 0 |
| Largest forecast distance from a binding threshold | 0.8341 bp | 6.6720 bp |
| Forecasts clearing the 26.7 bp requirement | 0 | 0 |

The seven correct predictions identified seven of 122 later source crosses across all classifiable clocks. The protected rule had no returns to measure. The diagnostic below removes only the distance requirement and charges the same modeled costs to each basket of three contracts per coin in BTC, ETH, SOL and XRP.

| Production model without the distance requirement | July | November |
|---|---:|---:|
| Offers / resolved / net winners | 4 / 3 / 0 | 4 / 3 / 0 |
| Directional gross on resolved baskets | +$1.14 | +$1.65 |
| Fees | $1.67 | $1.60 |
| Execution allowance | $0.85 | $0.81 |
| Net / stressed net | −$1.39 / −$2.65 | −$0.76 / −$1.97 |
| Matched reverse / always-long net | −$3.66 / −$1.39 | −$4.07 / −$2.55 |
| Other outcome | One inactive planning minute | One unresolved exit |
| Chronological candidate terminal result | −$1.39 | Unknown |

The demo model encountered seven inactive planning minutes and one undersized entry. No private order was submitted. The historical dates were already used by other studies, and part of November overlapped the source's earlier entry census. These observations do not constitute untouched forward validation.

The independent check rebuilt completed native candles, evaluated the original moving-average predicate at actual and hypothetical closes, tested prices just above and below each predicted boundary, and repeated the economic calculations for 72 signed leg occurrences across candidate and controls. These comparisons share the same underlying four-coin baskets. [Compact receipts and outcomes](rolloff_results.json.gz) · [Replay](rolloff.py) · [Verification](rolloff_checks.py)
