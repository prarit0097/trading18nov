# Independent check of the four-coin disagreement rule

**No account trade was feasible.** Exact fraction arithmetic on original production closing prices reproduced all 2,160 decisions. July had zero signals in 1,080 clocks; August had seven in 1,080. On all seven, SOL was the largest dollar leg at the agreed three-contract sizes and moved against BTC, ETH and XRP before entry. Three signals predicted a common upward move and four predicted a downward move.

| August fixed ten-minute endpoint diagnostic | Complete / signals | Net winners | SOL moved as predicted | Gross USD | Fees USD | Drag USD | Net USD | Stressed net USD |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Production | 7 / 7 | 0 | 1 / 7 | −9.7902 | 5.0400 | 2.5627 | −17.3929 | −21.1943 |
| Testnet | 5 / 7 | 1 | 1 / 5, plus one flat | −6.2355 | 3.9635 | 2.0153 | −12.2143 | −15.2037 |

Endpoint estimates require volume of at least three contracts in **each entire five-minute trade candle** at entry and at the ten-minute deadline. They use the two opening prices and assume the original sign. The candles cannot confirm displayed depth or three contracts fillable at their opens. Testnet SOL reported zero volume at both endpoints on August 21 at 22:35 UTC and at entry on August 25 at 02:05 UTC. Neither incomplete basket contributed P&L.

**Why the planner declined.** Each venue had $109.44 available under the 80% margin rule. On production, all seven baskets exceeded that budget even with every leg at 5× leverage. The planner’s minimum combined margin including fee reserves ranged from $116.02 to $130.39. On testnet, five baskets likewise required $119.70–$130.02 combined. On August 23 at 03:05 UTC, SOL alone failed the maximum-5× check. On August 25 at 02:05 UTC the prior SOL candle existed but had zero volume, so the model lacked an active planning price. Across candidate, reverse and buy-only variants all chronological and standalone portfolios had zero settlements.

The [independent verifier](breadth_gap_checks.py) reads the [archived production replies](positioning_public_evidence.json.gz) and [native testnet candles](round6-delta.json.gz), recomputes signs and costs, and captures the existing planner’s reason for each rejection without changing its decisions. Run `python -B breadth_gap_checks.py` for the per-clock evidence. The [verified result](breadth_gap_results.json.gz) has SHA-256 `49341e350f092ca88c80d34f315702ce799b5ca8f6c7321ad131c847d34104bf`.

