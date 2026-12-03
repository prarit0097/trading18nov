# Weekly US initial claims and ten-minute crypto returns

Only one of 93 later releases produced a forecast large enough to cover the preregistered stressed trading cost. The protected four-coin production replay lost $0.97 on that signal. The evidence supports keeping the rule out of the demo strategy.

## Forecast and return

The one signal occurred on December 11, 2025. Initial claims rose from a revised 192,000 to 236,000. The estimated ten-minute return was −28.73 basis points, clearing the 26.7 bp hurdle. The equal-weight BTC and ETH spot reference rose 3.68 basis points between one and eleven minutes after release. The four-coin short on production data had a gross loss of $0.23610, modeled fees of $0.487788459 and execution drag of $0.248028030. Net and stressed net were −$0.971916489 and −$1.3398247335. On the same clock both reversed and always-long portfolios returned −$0.499716489 after base costs. Demo data lacked enough eligible coins. The 2026 period generated zero forecasts above the hurdle. [Original December 11 release](https://oui.doleta.gov/press/2025/121125.pdf)

| BTC/ETH reference, ten-minute open to open | 2025 | Jan–Nov 2026 |
|---|---:|---:|
| Indexed releases with spot coverage | 46 | 47 |
| Nonzero forecasts | 44 | 46 |
| Correct gross direction | 17/44 | 19/46 |
| Profitable reference direction after base costs | 9/44 | 6/46 |
| Profitable reference direction after stressed costs | 5/44 | 1/46 |
| Actual absolute reference move exceeded stressed costs across nonzero forecasts | 12/44 | 9/46 |
| Mean signed gross return, basis points | −4.28 | −6.43 |

All 52 indexed 2024 releases had complete training data. The single through-origin slope was −0.01253683080560669. The later 93 releases had no training overlap. Three later releases had unchanged claims and therefore no directional forecast. Historical project studies can share market dates with this evaluation. The release input measured the change from the prior weekly level printed in each original report. A consensus forecast and the precise arrival time of each PDF at a trading client were unavailable. Concurrent announcements could also affect returns. [DOL archive](https://oui.doleta.gov/unemploy/claims_arch.asp) · [Binance spot data](https://developers.binance.com/docs/binance-spot-api-docs/rest-api/market-data-endpoints)

## First indexed release each month

Ignoring the magnitude hurdle on this preregistered panel yielded 2 profitable production baskets out of 18 with measurable outcomes. The combined net loss on those baskets was $23.690472576. One budget veto and two unknown exits matter when interpreting that figure.

| Production model, standalone at each clock | 2025 | Jan–Nov 2026 |
|---|---:|---:|
| Indexed months / nonzero first-release forecasts | 11 / 11 | 11 / 10 |
| Closed with enough evidence / wins | 10 / 1 | 8 / 1 |
| Gross P&L | −$5.439900 | −$4.004700 |
| Fees / drag | $5.240381 / $2.664601 | $4.203512 / $2.137379 |
| Base net / stressed net on closed baskets | −$13.344882 / −$17.297373 | −$10.345590 / −$13.516036 |
| Always-long / reversed net on matched baskets | −$12.555548 / −$2.508853 | −$4.414164 / −$2.141364 |
| Sequential terminal P&L reusing running cash | −$14.264238 | Unknown following incomplete exit evidence |

The 2025 production sequential drawdown was $14.264238. Demo data produced no verifiable monthly-panel completion. All 11 demo offers in 2025 lacked four eligible coins. Among ten offers in 2026, four lacked eligible coins, three failed the budget check, two lacked sufficient entry evidence and one had an unresolved exit. Account permissions, queue placement and private fills were outside this public historical test. A single qualified production replay cannot estimate future win probability with useful precision.

## Reproduction

Run `python -B claims_move_delta.py` for the venue replay, then `python -B claims_move_checks.py` for independent checks from the portable inputs. With populated source caches on F, `python -B claims_move_checks.py --raw` also validates 145 original releases, 290 spot receipts and 660 native pages. Eight venue, year and selection groups were independently reconciled. The frozen protocol SHA-256 is `1df70a8e39db1c9c0580539b88d700e803f8ced2354e07f075f54dbb08f3eed7`. The results SHA-256 is `f1416900f1938cf2ffbc547b40ab805b164ddf2bff56f3b8014fa8c375fddd46`. [Frozen protocol](claims_move_protocol.md) · [Independent checks](claims_move_checks.py)
