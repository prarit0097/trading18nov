# Remaining strategy backtests, round 91

Three strategies gained verified BTC and ETH scopes. Of the original 785 cases, **440 have tested scopes, 304 have documented exclusions, and 41 remain pending**. The workbook gained six results and now includes 5,792 tested catalogue entries.

## Tested scopes

- **#3820, equity protector.** The original 50,000 USDT BTC profile reproduces the publisher's five closed positions, gross P&L and native fees. The shown late long and cash reconcile to the archived market sample. The historical BTC and ETH rows use modeled 0.05% fees and historical signed funding. Both rows keep one open lot separate. [Evidence and reproduction](round91-3820/reproduce3820.md)
- **#4699, hourly-close variance reversion.** The chart-supported current BTC-hour-close profile matches 10 publisher markers and exact native BTC gross P&L. The reconstructed late long reconciles the displayed available balance. The BTC and ETH rows use inferred 0.01% fees and official funding. The exact external `USI:PCC` availability to crypto remains unresolved. [Evidence and reproduction](round91-4699/README.md)
- **#4957, RSI versus TOTAL2.** All 6,082 archived author BTC fills match the market reference within one price tick. The after-cost model holds the author order sequence fixed and scales the position size with closing equity. The separate ETH sample uses 300 published hourly RSI-ratio values and confirms 87 BTC entries over the visible shared interval. Both workbook rows use 0.05% modeled fees and actual funding rates. [Evidence and reproduction](round91-4957/README.md)

| Scope | Net wins / closes | Gross P&L | Fees | After fees | Funding | Net P&L | Closed net drawdown |
|---|---:|---:|---:|---:|---:|---:|---:|
| #3820 BTCUSDT | 2 / 5 | 526.79 | 133.50 | 393.29 | −27.73 | 365.56 | 726.44 |
| #3820 ETHUSDT | 3 / 6 | 114.57 | 9.71 | 104.86 | −0.11 | 104.75 | 14.93 |
| #4699 BTCUSDT | 7 / 10 | 1,373.01 | 20.11 | 1,352.90 | −4.15 | 1,348.75 | 254.99 |
| #4699 ETHUSDT | 4 / 8 | 890.14 | 16.09 | 874.06 | −15.19 | 858.87 | 119.13 |
| #4957 BTCUSDT | 3,085 / 6,081 | 1,328,695.64 | 2,297,775.92 | −969,080.28 | −20,688.20 | −989,768.48 | 1,669,398.17 |
| #4957 ETHUSDT | 56 / 100 | 126,174.10 | 98,532.22 | 27,641.87 | +221.29 | 27,863.16 | 93,631.09 |

All amounts are in USDT. The drawdown percentage in the workbook uses starting capital. In #4957, the after-cost BTC drawdown from the running closed-equity peak is 99.45%. ETH uses a different, much shorter period, so the two P&L totals do not support a direct market comparison.

## Pending scope

**#4650, indicator stop and target.** The original historical template, repeated short-height chart traces and official signed tape corroborate a one-BTC terminal short. The modeled 2,496.1199 USDT margin and 9,767.301 USDT floating loss match the publisher. The closed path has different fills, fees and gross P&L. The exact zero-quantity planner remains unresolved. [Evidence and reproduction](round91-4650/fmz-native-round91-4650-template-terminal-short.md)

## Verification

The [coverage audit](remaining-backtest-round91-coverage.json) accounts for all 44 cases pending at the start. The project test suite passed 342 tests and 89 subtests. Both Delta Demo entry holds were present.
