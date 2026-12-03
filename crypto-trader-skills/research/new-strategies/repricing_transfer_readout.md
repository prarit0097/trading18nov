# Does the entry-price veto transfer to the March residual strategy?

**The check separated profitable and losing candle-price observations in both March partitions before portfolio admission. It did not establish better account results.** Under the portfolio limits just one retained and one rejected standalone basket had fully measurable exits. Both chronological accounts entered the same first basket and suspended with an unknown exit. This finding supports further observation of the entry-price check. It does not qualify the strategy or the check for account trading. [Registered transfer](repricing_transfer_protocol.md) · [Full results](repricing_transfer_results.json)

The original residual model predicts a ten-minute log return for each of BTC, ETH, SOL and XRP. This experiment converted each forecast to a terminal trade-price target at its original decision clock. It kept the sides, contract sizes and 26.7 bp stressed cost threshold fixed, then recomputed the remaining expected dollar move using each active entry-minute open. If the expected move fell to or below the same hurdle, the rule rejected the basket. All 140 existing signals across 14 UTC dates were included. None of the 140 had archived contemporaneous executable bid and ask in this test. [Original signal and eligibility rules](residual_newdays_protocol.md) · [Transfer calculation](repricing_transfer.py)

| Same March signals | Retained | Rejected | Entry price unavailable |
|---|---:|---:|---:|
| Original signals | 24 | 22 | 94 |
| Complete four-coin costed candle paths before portfolio filters | 5 | 8 | 0 |
| Net-winning candle paths | 4 | 0 | — |
| Gross USD on complete paths | +15.1710 | −38.3469 | — |
| Fee / execution allowance USD | 3.2075 / 1.6309 | 5.2285 / 2.6586 | — |
| Net USD / stressed net USD | +10.3326 / +7.9133 | −46.2339 / −50.1775 | — |
| Always-long net on the same complete paths | −7.7756 (5) | −22.8129 (8) | — |
| All-signal mark endpoint net USD | −19.2250 | −21.0718 | −82.9869 |
| Positive mark endpoints / observed | 5/24 | 5/22 | 26/94 |

The first partition had four priced retained baskets (+$6.3066) and five priced rejected baskets (−$29.5958). The second had one priced retained (+$4.0260) and three priced rejected (−$16.6382). Two large losing candle outcomes account for $41.2479 of the rejected group's $46.2339 net loss. The other six also lost. In the 24 retained signals, 19 candidate exits could not be fully priced; 14 of 22 rejected signals also lacked a complete exit. A success rate inferred only from the five priced retained cases would be sensitive to this missing exposure. Fee-adjusted mark-to-mark endpoints, fully observed for all signals, were negative in all three groups. [Results by clock and chronological partition](repricing_transfer_results.json)

**What could the account have done?** Under the $136.80 starting cash, 80% margin allocation, up to 5× leverage, three contracts per leg, $10 leg and $30 daily planned risk gates, 12 retained and seven rejected baskets could enter standalone. Only one per group settled in the candle model. The retained result was +$4.0260 (+$3.5689 stressed), against +$4.2960 always-long and +$4.1598 mirrored on that same clock. The rejected result was −$0.6169 (−$1.0719 stressed), against +$4.5194 always-long and +$3.7892 mirrored. Removing that one loss is the only observed portfolio-admissible improvement among the priced cases. The remaining 17 admissible exposures lack complete exits.

Both sequential accounts began with 16 planning vetoes and one reserve veto before their first entry, on March 19 at 13:05 UTC. The repricing check retained it. SOL and XRP each reported less than three contracts in the deadline minute. Both accounts consequently suspended, with zero prior closes and 122 later signals skipped. Their terminal P&L, drawdown and win rates remain unknown. Entries, stops, targets and deadlines are historical price sensitivities, and three contracts of total minute volume do not prove depth at the open. Zero account orders were placed. [Per-leg paths and account state](repricing_transfer_results.json)

The audit grouped eight public trade/mark requests per date into 112 queries, retaining only the registered opening and exit windows. Independent arithmetic reproduced 140 target vectors and classifications, all matched mark endpoints, stop/target chronology and costs across 441 priced leg sensitivities including controls. It also reconciled 344 rows with the earlier four-clock minute capture. Run `python -B repricing_transfer_checks.py` to verify offline. [Portable minute observations](repricing_transfer_minutes.json.gz) · [Independent verifier](repricing_transfer_checks.py)
