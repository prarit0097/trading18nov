# Did the ten options signals predict the external market direction?

**The proposed direction was correct on 15 of 40 individual coin moves and produced a gross gain on 3 of 10 baskets.** Across the ten fixed clocks, the gross change was **−12.3891 USDT**. Only one basket remained positive after costs. Applying the original cost assumptions yielded **−21.3400 USDT net**. The underlying Binance perpetuals provided both endpoint prices. Actual prices and P&L on the Delta demo account remain unknown. [Frozen endpoint comparison](option_external_protocol.md) · [Public archive rows](option_external_evidence.json.gz) · [Delta coverage](option_delta_readout.md)

| Direction on identical clocks | Positive coin moves / 40 | Positive gross baskets / 10 | Gross USDT | Positive net baskets / 10 | Net USDT | Positive stressed baskets / 10 | Stressed net USDT |
|---|---:|---:|---:|---:|---:|---:|---:|
| Registered signal | 15 | 3 | −12.3891 | 1 | −21.3400 | 1 | −25.8155 |
| Reversed signal | 25 | 7 | +12.3891 | 5 | +3.4382 | 3 | −1.0373 |
| Always long | 21 | 6 | −1.8927 | 4 | −10.8436 | 2 | −15.3191 |

There were no unchanged coin endpoints. The registered signal correctly called 4/10 BTC, 4/10 ETH, 2/10 SOL and 5/10 XRP moves. Gross basket returns weight the price changes by the original 0.003 BTC, 0.03 ETH, 3 SOL and 3 XRP exposures. Fees of 5.9338 USDT and execution drag of 3.0172 USDT were identical across directions. They use the assumed 5.9 bp fee and 3 bp drag per side. The stress case increases both by 50%. [All legs and matched controls](option_external_results.json)

| Decision UTC, 2026 | Direction | Correct coins / 4 | Signal gross | Signal net | Reversed net | Long net |
|---|---|---:|---:|---:|---:|---:|
| Feb 5 16:05 | Long | 1 | −1.4604 | −2.3779 | +0.5429 | −2.3779 |
| Feb 5 18:05 | Short | 1 | −1.3104 | −2.2177 | +0.4031 | +0.4031 |
| Feb 5 19:05 | Long | 1 | −0.4053 | −1.3103 | −0.4997 | −1.3103 |
| Feb 5 21:05 | Long | 0 | −7.9308 | −8.8062 | +7.0554 | −8.8062 |
| Feb 5 22:05 | Short | 0 | −0.9228 | −1.7898 | +0.0558 | +0.0558 |
| Feb 6 07:05 | Short | 2 | −0.7347 | −1.6124 | −0.1430 | −0.1430 |
| Feb 6 08:05 | Short | 0 | −2.9946 | −3.8731 | +2.1161 | +2.1161 |
| Feb 6 13:05 | Long | 4 | +2.3379 | +1.4293 | −3.2465 | +1.4293 |
| Feb 6 14:05 | Long | 2 | +0.3177 | −0.5932 | −1.2286 | −0.5932 |
| Mar 8 18:05 | Short | 4 | +0.7143 | −0.1887 | −1.6173 | −1.6173 |

All ten clocks passed the independent, reset-cash affordability proxy under each of the three directional choices. Across the registered directions the modeled margin ranged from 101.12 to 107.37 against a 109.44 cap. Combined planned risk ranged from 8.14 to 8.52. This uses external Binance prices, approximate USD/USDT parity and the campaign's fixed Delta specifications. Actual exchange margin, spread, fill quantity, funding and intraminute stop/target paths are outside this endpoint calculation.

**Decision.** The original directions lost before costs. The reverse control's small base-cost profit disappears under stress, and its best observation (+7.0554 USDT) exceeds its combined net gain. All ten clocks came from just three UTC dates. The data support keeping both directions out of demo promotion.

The offline replay verified prices from eight February and March monthly Binance USD-M archives against their published checksums. An independent calculation checked 120 raw rows, the separation between signal formation and future prices, all 30 matched basket outcomes and all 120 modeled leg-level affordability checks. Run `python -B option_external_verify.py` beside the evidence. [Verification](option_external_verify.py) · [External market archive](https://data.binance.vision/?prefix=data/futures/um/monthly/klines/)
