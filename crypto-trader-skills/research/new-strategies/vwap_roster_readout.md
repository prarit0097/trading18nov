# Did a lower-risk four-coin basket make the BTC traded-value signal profitable?

**Keep this rule out of the next demo batch.** The risk-ranked basket won **1 of 15** fully priced production simulations and lost **$11.04** after costs. Both historical demo periods produced zero admitted baskets. The smaller roster lost less than the fixed BTC/ETH/SOL/XRP basket on common entry clocks, but the direction lost to both all-long and reversed controls in each period. [Registered rule](vwap_roster_protocol.md) · [Decisions, prices, risk checks and account paths](vwap_roster_results.json.gz)

Six minutes before entry, the rule selected the affordable combination of four coins with the lowest variance of historical five-minute dollar moves. It then waited for BTC spot to cross the price paid per coin over the preceding two hours (quote volume divided by base volume). An upward crossing meant long, a downward crossing short. Each coin had three Delta contracts. The five-market universe includes DOGE. All margin/risk checks applied to the chosen roster both before the trigger and before/opening the prospective trade. The original catalogue strategy uses RSI of VWAP; its historical win rate, entry algorithm and exits were not used as evidence for this rule. Native product conditions use archived snapshots and external spot USDT values approximate dollars when forming the covariance ranking. [Pinned catalogue source](https://github.com/fmzquant/strategies/blob/7853bb2bf262c4567ac238d3552d97f0e50cb801/RSI-Breakout-VWAP-Strategy.md)

| Historical production candles, 2026 UTC | Hourly clocks | BTC crosses | Net wins / standalone priced | Gross | Fees | Execution allowance | Net | 1.5× cost net |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| June 2–6 | 120 | 14 | 0/8 | −$2.2314 | $2.8133 | $1.4305 | −$6.4752 | −$8.5972 |
| August 4–8 | 120 | 18 | 1/7 | −$0.0684 | $2.9788 | $1.5146 | −$4.5618 | −$6.8085 |

The common clocks show where the difference came from. All columns below use the same eight June or seven August decisions. The controls maintain three contracts per constituent. The original fixed basket priced more standalone opportunities overall, 13 in June and 14 in August.

| Paired standalone production baskets | Minimum variance | Original four | Maximum variance | Reversed minimum roster | All-long minimum roster |
|---|---:|---:|---:|---:|---:|
| June, 8 clocks | −$6.48 | −$9.12 | −$9.35 | −$2.01 | −$1.97 |
| August, 7 clocks | −$4.56 | −$5.52 | −$5.66 | −$4.43 | −$4.56 |

The chosen composition differed from the original four on seven of eight matched June clocks and four of seven August clocks. Median opening notional on those clocks fell from $447.58 to $271.43 in June and $474.71 to $277.99 in August. In August original-four gross was +$0.4026 while minimum-variance gross was −$0.0684. Lower turnover cost explains the improved August net relative to the original four. The August all-long control beat the candidate by $0.0042 before rounding.

**Running accounts.** June production settled two baskets for −$0.04991 before a later unpriceable exit suspended admissions. Its observed realized drawdown was $0.04991. August production encountered an unpriceable exit before recording any complete settlement. Terminal equity and drawdown are unknown in both production simulations. The native demo books of simulated cash ended at $136.80 in both periods, with zero exposure and zero drawdown. Of 32 direction signals, 28 lacked four affordable, active coins at roster selection and four lost activity at the recheck. Zero fills leave demo win rate undefined. Neither venue’s candles establish historical executable depth or account profit.

The separate checker reproduced all 240 UTC clocks on both venues, the BTC triggers, same-time covariance ranking and affordability using separate leverage enumeration, outcome fees and paired counts. It compared 60 external Binance archives/checksums and 190 Delta candle response reductions against cached source bodies. Reproduce with `python -B vwap_roster.py` and `python -B vwap_roster_checks.py --raw`. [Independent checks](vwap_roster_checks.py) · [Source capture](vwap_roster_capture.py)
