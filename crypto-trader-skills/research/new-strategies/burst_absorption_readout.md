# Did heavy trading that failed to move BTC and ETH predict reversal?

The rule produced 36 first daily signals in 19,872 funding-clear five-minute clocks. Only 26 standalone four-market baskets could be priced on production candles. Eight won after costs. The observed gross gain of $4.5639 became **−$16.6443 net** after $14.0593 commission and $7.1488 modeled execution cost. None of the 36 historical demo proposals produced a fully priced basket. The third production month included two unresolved standalone exits. These numbers describe observed subsets. [Registered activity clock](burst_absorption_protocol.md)

| Month (UTC) | All coincident triggers / first daily | Production wins / settled | Gross USD | Fee USD | Execution allowance USD | Net USD | Net at 1.5× costs | Reverse / long net on the same priced clocks |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| March 2026 | 18 / 14 | 4/9 | +2.2020 | 5.0419 | 2.5637 | −5.4035 | −9.2063 | −9.8075 / −9.5669 |
| July 2026 | 12 / 10 | 3/10 | +6.6030 | 5.7095 | 2.9031 | −2.0096 | −6.3159 | −15.2156 / −7.0412 |
| November 2026 | 16 / 12 | 1/7 | −4.2411 | 3.3080 | 1.6820 | −9.2311 | −11.7261 | −1.1229 / −5.0740 |

The candidate beat both direction controls in March and July, then lost to both in November. The sequential production simulations lost $4.58 and $2.01 in the first two periods, with maximum realized drawdowns of $6.47 and $2.46. The November account suspended when an entered basket lacked a verified exit. Its terminal P&L and drawdown are unknown. The March and July demo replays each had an unknown exit and the November demo replay had no admissions. The separately enrolled equal-weight Binance futures ten-minute endpoints had 5/14, 4/10 and 1/12 net wins, with mean returns of −23.51 bp, −2.84 bp and −33.34 bp respectively.

Independent replay checked complete source-grid coverage, bar availability and timestamps, taker direction, UTC funding and first-of-day selection, endpoint markouts and the original 1,130 Delta responses. The portfolio checker retraced four-of-five selection, signed risk, order chronology, stops, exit evidence, commission, drag, drawdown and the matched controls. The bar model uses whole-minute volume for observability and models fills from candle prices. It gives no exchange fill evidence. The rule failed the predeclared later-period requirement and stays out of demo admission. [Source and portfolio checker](burst_absorption_checks.py) · [Trigger and replay](burst_absorption.py)
