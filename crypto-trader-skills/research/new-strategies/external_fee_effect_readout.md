# Would zero closing fees have made the demo trades profitable?

**No. With the 209 observed trades held fixed, waiving every closing commission including its GST would have reduced the loss from $23.9012 to $12.9978.** Winners would have increased from 49/209 (23.44%) to 68/209 (32.54%). All five coins would still have lost money in aggregate. The ledger recorded −$2.0640 of price P&L and −$0.0293 of funding. Even removing both entry and exit commissions from the same fills leaves −$2.0933. [Grouped results](external_fee_effect_summary.json)

| Contract | Closed trades | Gross price P&L USD | Entry fees USD | Closing fees USD | Actual net USD | Net with zero closing fees USD | Wins, actual → hypothetical |
|---|---:|---:|---:|---:|---:|---:|---:|
| BTCUSD | 47 | +0.4770 | 4.7327 | 4.7330 | −9.0078 | −4.2748 | 10 → 16 |
| ETHUSD | 61 | +0.7545 | 1.7364 | 1.7368 | −2.7295 | −0.9927 | 16 → 25 |
| SOLUSD | 36 | −3.0300 | 4.2947 | 4.2931 | −11.6178 | −7.3247 | 8 → 8 |
| XRPUSD | 60 | −0.0885 | 0.0931 | 0.0931 | −0.2753 | −0.1822 | 15 → 19 |
| DOGEUSD | 5 | −0.1770 | 0.0475 | 0.0474 | −0.2708 | −0.2234 | 0 → 0 |
| **All** | **209** | **−2.0640** | **10.9045** | **10.9034** | **−23.9012** | **−12.9978** | **49 → 68** |

**How the amounts were measured.** The November 18–19, 2026 demo ledger contained 209 verified long trades of three contracts each. Each had one opening and one closing taker fill. All 418 fills matched individual USD commission postings, including the pre-tax charge and GST, and all 209 reconciled to the workbook. The counterfactual adds only the observed qualifying closing charge to each trade's actual net. The total add-back is $10.90339431, including $1.66322962 in closing GST. No fill used credits. The underlying entry, exit, funding and hold duration remain the empirical values. This is a same-fill cost sensitivity and gives no estimate of future win probability. [Checker](external_fee_effect.py)

**Duration and offer terms.** Delta India lists a 30-minute window for BTCUSD and ETHUSD, and 15 minutes for the other futures covered here. Each observed holding time, measured between its actual fills, was between 10 minutes 0.86 seconds and 12 minutes 32.26 seconds. All 209 therefore meet the published time condition. Delta requires prior consent from an eligible KYC-verified user and excludes certain account categories. The available evidence does not establish participation, demo/API applicability or a retroactive credit. [Futures Scalper Offer](https://www.delta.exchange/support/solutions?articleId=80001149608)

**Rates.** Delta's examples quote 0.02% maker and 0.05% taker before GST. The fees page specifies 18% GST on trading fees. In this historical demo sample, the recorded pre-tax charge on every fill instead reconciled to 0.045% of the recorded notional within $0.00000002, plus 18% GST, giving an effective 0.0531%. The calculation uses each recorded charge and makes no assumption about why the historical rate differed. [Delta fees](https://www.delta.exchange/fees) · [Published maker and taker examples](https://www.delta.exchange/support/solutions?articleId=80001149608)

Running `python -B external_fee_effect.py` checks the shared workbook, per-coin aggregates and arithmetic. With the local ledger available, add `--private-ledger PATH` to recheck every fill against its wallet debit and recover the exact fee split. Only grouped results are published.
