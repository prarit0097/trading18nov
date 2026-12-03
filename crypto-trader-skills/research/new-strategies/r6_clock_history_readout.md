# How often did the registered London and New York windows produce an R6 signal?

**New York produced at least one reconstructed signal on 11 of 14 dates (78.6%). London did so on 4 of 14 (28.6%).** Across all 504 scheduled clocks, 62 passed the original historical decision gates. Twelve of the 14 dates had at least one signal. London was first on four, New York on eight, and neither signalled on two. Three dates had signals in both windows.

These are observed frequencies in fourteen previously used calendar days. They measure neither the probability of filling a demo order nor the next session’s win rate. The secondary minute model could fully price only 14 of 62 hypothetical baskets. Four were profitable; the priced subset lost $12.42 after fees and modeled execution drag, with nine other admitted exits unobservable. Some hypothetical holdings overlap.

## Registered clock coverage

The London window ran 07:55–09:20 UTC every day. New York ran 14:25–15:50 UTC. Each had 18 decisions per date. The funding rule excluded the top of an hour and positions whose ten-minute hold could reach the next hour. No scheduled five-minute Binance feature or Delta history window was missing after the explicitly labeled December 2 source fallback.

| Session and dates | Scheduled clocks | Funding excluded | Inactive prior Delta candle | R6 abstentions | Signals | Sessions with ≥1 signal |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| London, all dates | 252 | 70 | 11 | 157 | 14 | 4 / 14 |
| New York, all dates | 252 | 56 | 5 | 143 | 48 | 11 / 14 |
| London, weekdays | 180 | 50 | 9 | 118 | 3 | 2 / 10 |
| New York, weekdays | 180 | 40 | 2 | 91 | 47 | 10 / 10 |
| London, weekends | 72 | 20 | 2 | 39 | 11 | 2 / 4 |
| New York, weekends | 72 | 16 | 3 | 52 | 1 | 1 / 4 |

On weekdays, the first window to signal was London twice and New York eight times. On weekends, London was first twice, while both remaining weekend dates had no signal. The windows share market conditions and nearby clocks can repeat the same positioning change. Treat the 62 signals as clustered observations.

| UTC date, 2026 | London count | First London UTC | New York count | First New York UTC |
| --- | ---: | --- | ---: | --- |
| Nov 19 | 0 | — | 5 | 15:15 |
| Nov 20 | 0 | — | 9 | 15:05 |
| Nov 21, Sat | 7 | 08:10 | 1 | 15:40 |
| Nov 22, Sun | 4 | 08:30 | 0 | — |
| Nov 23 | 0 | — | 5 | 15:10 |
| Nov 24 | 2 | 09:05 | 4 | 15:25 |
| Nov 25 | 0 | — | 10 | 14:25 |
| Nov 26 | 0 | — | 5 | 15:10 |
| Nov 27 | 1 | 08:10 | 1 | 15:45 |
| Nov 28, Sat | 0 | — | 0 | — |
| Nov 29, Sun | 0 | — | 0 | — |
| Nov 30 | 0 | — | 2 | 15:25 |
| Dec 1 | 0 | — | 4 | 15:10 |
| Dec 2 | 0 | — | 2 | 15:15 |

## Native testnet minute replay

Each signal received the same $136.80 starting cash, no prior exposure, and three contracts on each of BTC, ETH, SOL and XRP. This standalone comparison keeps all signals, including those too close to carry consecutive ten-minute positions in one account. The archived five-minute signal could be observable while the one-minute entry or exit lacked activity. Fees here are 5.9 bp per side plus 3 bp execution allowance. Stressed costs multiply both by 1.5.

| Session | Signals | Inactive prior minute | Insufficient entry volume | Admitted, unknown exit | Wins / priced baskets | Gross USD | Fees USD | Drag USD | Known net USD | Stress net USD |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| London | 14 | 6 | 4 | 1 | 1 / 3 | +1.11 | 1.55 | 0.79 | −1.23 | −2.40 |
| New York | 48 | 20 | 9 | 8 | 3 / 11 | −2.55 | 5.72 | 2.91 | −11.19 | −15.50 |

The count of fully priced outcomes is a property of historical candles, not a fill rate. Aggregate trade volume can arrive after the modeled opening price. The archive contains no contemporaneous four-coin order book, account cash, local receipt timestamps, or revision history establishing what could have traded.

## Sources and reproduction

The [protocol](r6_clock_history_protocol.md) fixes the dates, both sessions, ten-minute holding horizon and seven-observation Binance lag. The [calendar](positioning_session_protocol.md) and [divergence rule](round6_rules.py) retain their original versions. Binance supplied 104 verified daily ZIPs for Nov 19–Dec 1 (two archive types, four symbols, thirteen dates). The eight Dec 2 ZIP endpoints lacked published archives at capture time. All four symbols were reconstructed for that date using 32 original-definition public five-minute REST requests across both sessions. These responses can use different ratio precision than the daily archives. Excluding this fallback date leaves London at 4/13 and New York at 10/13. Native Delta coverage was obtained with 56 five-minute public response pages plus 96 one-minute traded/mark pages for the signalled dates.

The [portable inputs](r6_clock_history_inputs.json.gz) contain the exact lagged feature rows, trimmed candle paths, source hashes and query identities. SHA-256 is `85bd0c9c824c80bc32a96f6e797de049382e29875ec0fc97a288d448531cba6e`. Run `python -B r6_clock_history.py` to reconstruct and verify the [per-date results](r6_clock_history_results.json). The [independent checks](r6_clock_history_checks.py) cover source, decision and economic reconstruction. No authenticated account action or live schedule change occurred.

