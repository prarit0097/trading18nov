# July and August transfer of the seasonal four-coin screen

The earlier-day screen kept **zero of 24 residual signals** in two additional ten-day evaluation windows. It kept 2 of 12 in the November study. Across 30 evaluation days the resulting rule produced no native demo settlements. Its two modeled production settlements both occurred in November and earned $0.066 at base costs, losing $0.735 under cost stress. There is insufficient evidence to estimate its win probability for trading. [November results](seasonal_room_readout.md)

| Evaluation dates (UTC) | Passing intraday offsets | Later clock opportunities retained | Original residual offers | Gated residual offers |
|---|---:|---:|---:|---:|
| July 11–20 | 1/72, 15:20 UTC | 10/720 | 9 | 0 |
| August 11–20 | 0/72 | 0/720 | 15 | 0 |

July 1–10 and August 1–10 separately supplied the same-time-of-day medians. For each month four official Binance USD-M minute archives passed their published checksums. The ten later days contributed no prices to their respective screen. All 1,440 later clocks had the eight endpoint marks across the two venues. With perfect direction chosen after the move, 3/10 July selected production endpoints could cover stressed costs, versus 58/710 outside. Native demo counts were 3/10 and 61/710. In August, all 36/720 stressed-cost-capable production endpoints and 40/720 demo endpoints were outside the screen. A price move can cover costs even when recent training days at that time were quiet.

| Original residual, independent offered baskets | Settlements | Wins | Gross | Fees | Execution allowance | Net | Stressed net | Chronological max drawdown |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| July demo | 0/9 | — | — | — | — | — | — | Unknown |
| July production | 8/9 | 0 | −$0.40 | $4.52 | $2.30 | −$7.22 | −$10.64 | $7.22 |
| August demo | 1/15 | 0 | −$0.59 | $0.58 | $0.29 | −$1.46 | −$1.90 | $1.46 |
| August production | 10/15 | 0 | $1.55 | $5.64 | $2.87 | −$6.96 | −$11.22 | $6.96 |

Declining all residual offers avoided $14.18 of modeled production losses across the two periods. Every July/August comparison of the gated residual against same-clock long or reverse has denominator zero. On demo, one July entry had an unknown exit, so its total avoided loss or profit is unknown. The gated always-long control did have ten July offers. Its production model won 3/10 for −$2.43 net and −$6.71 stressed. Its demo model settled only one of ten, earning $2.07 net and $1.64 stressed. The August screen gave this control no opportunities.

The eight July production residual losses were concentrated on July 18 (two, −$1.52) and July 19 (six, −$5.70). August's ten were concentrated on August 12 (four, −$2.76), 13 (four, −$3.07), 16 (one, −$0.83) and 18 (one, −$0.29). The August 20 residual generated two offers and neither settled. The small number of dates and empty filtered groups preclude a reliable trade-level or day-level profitability interval.

The portable results retain every calendar day and arm, costs, independent and chronological results, inactive entry and unobservable exit states, and per-clock settlement. An independent replay reproduced all earlier-day medians and 1,440 later classifications, both venues' marks and the modeled outcomes. Run `python -B seasonal_room_transfer.py` and `python -B seasonal_room_checks.py 07 08` in this directory. Add `--raw` to the checker to compare saved venue inputs with the original response cache and training inputs with the official Binance archives. [Registration](seasonal_room_transfer_protocol.md) · [July results](seasonal_room_07_results.json.gz) · [August results](seasonal_room_08_results.json.gz)
