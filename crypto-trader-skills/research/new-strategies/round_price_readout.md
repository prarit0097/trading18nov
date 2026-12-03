# Does rejection at a whole-thousand Bitcoin price predict a profitable four-coin trade?

The four-coin rule lost after costs in both evaluation periods. Across 40 priced production-candle baskets in August and November it won 10, made **+$6.64 gross** and lost **$25.67 net**. The corresponding public demo-candle model settled just 3 of 47 offered baskets across the two periods. All three lost. There were no actual account orders. Retire this rule from consideration for the next demo batch. [Registered method](round_price_protocol.md) · [Decisions, costs, controls and returns](round_price_results.json.gz)

The rule looks for a BTC trade candle and a BTC mark candle that both crossed the same multiple of USD 1,000 and returned to their starting side. Five minutes after that candle closed, the model proposed three contracts each in BTC, ETH, SOL and XRP in the rejection direction. Each period had 720 possible decisions. Ten July decisions, 19 August decisions and two November decisions lacked sufficient input. The test used the original risk checks and protected ten-minute exits. A losing or missing price on one leg affects the basket.

| Original grid on production candles | Signals | Settled standalone baskets | Net wins | Gross USD | Fees USD | Additional execution cost USD | Net USD | Net with 1.5× costs USD |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| July, development | 18 | 17 | 2 | +0.83 | 9.64 | 4.90 | −13.70 | −20.97 |
| August, evaluation | 13 | 9 | 0 | −2.29 | 5.15 | 2.62 | −10.05 | −13.93 |
| November–December, evaluation | 34 | 31 | 10 | +8.93 | 16.28 | 8.28 | −15.62 | −27.90 |

The always-long and reversed policies lost $35.08 and $33.73 on November's same 31 production clocks, compared with $15.62 lost by the rule. In August both controls lost less than the rule. The predeclared half-thousand comparison identified 13, 10 and 26 different clocks across the three periods. No signal times overlapped the primary grid. Its priced standalone production baskets returned −$8.83, −$5.58 and −$22.52 respectively; shifting the grid provided no repeatable advantage in these observations.

| Historical account path for the original grid | July | August | November–December |
|---|---:|---:|---:|
| Demo standalone net wins / settled | 0/3 | 0/0 | 0/3 |
| Production chronological settled before period end or suspension | 17 | 2 | 4 |
| Production chronological terminal net | −$13.70 | Unknown | Unknown |
| Demo chronological terminal net | Unknown | Unknown | Unknown |

The sequential model suspended entries after an opened basket's exit could not be priced. A zero settlement count leaves win rate undefined. Positive gross returns cover neither fees nor the separate execution allowance automatically. The standalone sample includes only fully priced baskets, and each resets cash. Each later chronological test fell below the minimum of 30 completed baskets. A day-bootstrap cannot reverse that decision. Market-day reuse, candle-level execution and limited testnet liquidity prevent interpreting the observed fractions as future win probabilities.

The independent replay reproduced classifications for the two grids at all 2,160 decision times. It checked 72 portfolio paths (two grids, three periods, two venues, three direction policies, two account conventions) and control returns on common clocks. The raw option also matched the exported native five-minute and production one-minute observations to the archived exchange responses. Use `python -B round_price.py` and `python -B round_price_checks.py --raw` from this directory. [Replay](round_price.py) · [Independent checks](round_price_checks.py)
