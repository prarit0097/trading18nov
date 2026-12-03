# Earlier-day price movement as a four-coin entry screen

Across ten later dates, the frozen screen identified hours in which prices more often moved far enough to cover costs. It did not establish a profitable direction. The Delta demo model could enter neither of the two residual signals it retained. On production prices those two modeled baskets earned **$0.066 after base costs** and **lost $0.735 under stressed costs**.

The screen used only November 11–20 to estimate movement at each exact UTC minute. Seven of 72 offsets passed. They were 02:05, 14:35, 15:05, 15:35, 17:20, 17:35 and 23:05 UTC. Those same times were applied without updates on November 22–December 1. The project had previously studied these dates. Only the new screen was frozen before testing.

| Outcome using all four mark open-to-open moves | Selected (70 clocks) | Outside screen (650 clocks) |
|---|---:|---:|
| Demo, maximum move above base costs | 36/70 (51.4%) | 196/650 (30.2%) |
| Demo, maximum move above stressed costs | 24/70 (34.3%) | 99/650 (15.2%) |
| Production, maximum move above base costs | 39/70 (55.7%) | 223/650 (34.3%) |
| Production, maximum move above stressed costs | 27/70 (38.6%) | 116/650 (17.8%) |

These ceilings grant advance knowledge of all four subsequent directions. The actual rule had to choose its directions with information available at entry. Candles cannot establish executable depth or a fill. The standalone model allocates fresh capital to each offer.

| Historical model | Offers | Settled | Net wins | Before costs | Fees | Execution allowance | After costs | Stressed |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Demo residual | 12 | 2 | 1 | −$2.39 | $1.07 | $0.55 | −$4.01 | −$4.82 |
| Demo residual with screen | 2 | 0 | — | — | — | — | — | — |
| Demo always-long | 720 | 54 | 13 | $3.34 | $28.51 | $14.50 | −$39.67 | −$61.18 |
| Demo always-long with screen | 70 | 10 | 4 | −$5.91 | $5.22 | $2.65 | −$13.78 | −$17.71 |
| Production residual | 12 | 12 | 3 | $5.78 | $6.36 | $3.24 | −$3.82 | −$8.62 |
| Production residual with screen | 2 | 2 | 1 | $1.67 | $1.06 | $0.54 | $0.07 | −$0.74 |
| Production reverse at these same two decisions | 2 | 2 | 0 | −$1.67 | $1.06 | $0.54 | −$3.27 | −$4.07 |
| Production always-long | 720 | 619 | 109 | −$32.00 | $326.93 | $166.23 | −$525.16 | −$771.74 |
| Production always-long with screen | 70 | 62 | 13 | −$20.78 | $32.71 | $16.63 | −$70.13 | −$94.80 |

The chronological production residual model measured the same two screened settlements with $0.62 maximum drawdown. The unrestricted residual had $3.82 drawdown. On demo, both screened clocks lacked active prior trades, leaving equity flat. All four always-long chronological accounts stopped at their first entered basket with an unknown exit; their terminal return and drawdown remain unknown. The two residual settlements give little evidence on future win probability.

An independent implementation reproduced all 720 decisions, exact seasonal medians, both venues' hindsight counts, each known basket settlement, fees, stress, and chronological statuses. Run `python -B seasonal_room.py` and `python -B seasonal_room_checks.py` from this directory. Adding `--raw` to the checker compares captured Delta venue responses against cached originals. [Frozen rule](seasonal_room_protocol.md) · [Results and per-clock evidence](seasonal_room_results.json.gz)
