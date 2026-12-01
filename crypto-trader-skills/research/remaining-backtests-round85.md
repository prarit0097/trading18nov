# Remaining strategy backtests, round 85

Two strategies gained scored historical scopes and four pending cases gained verified evidence. Of the original 785 cases, **427 have tested scopes, 304 have documented exclusions, and 54 remain pending**. The workbook gained three result rows and now includes 5,779 tested catalogue entries.

## Tested scopes

- **#2828, FMZ RSI and retro-weighted moving average.** The source-based replay uses the publisher-confirmed 50,000 USDT seed, 45 calendar days of prior warm-up, daily decisions, hourly bracket evidence, original 0.18% commission and three-tick slippage. The independent verifier reproduced eight entries and eight exits across BTC and ETH. Each market produced two wins in four trades and finished flat. Funding is separately modeled using public rates and available marks. The publisher's exact host outcomes remain independently documented. [Evidence and reproduction](round85-2828/README.md)
- **#3854, FMZ BTC spot moving averages.** The exact publisher program, dependent framework and plotting library ran with FMZ's official calculation helpers in a declared one-minute Binance experiment. The complete 0.5 BTC buy and 0.4995 BTC cover had no residual. The archived depth and signed trades verify the consumed price levels and action clocks. Original 2017 deployment settings remain unknown. [Evidence and reproduction](round85-3854/reproduce3854.md)

| Scope | Closed trades | Net wins | Gross P&L | Fees | After-fee P&L | Modeled funding | Net P&L | Closed drawdown |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| #2828 BTCUSDT | 4 | 2 | 7,348.23 | 764.25 | 6,583.98 | −946.19 | 5,637.79 | 6,825.08 |
| #2828 ETHUSDT | 4 | 2 | 5,038.54 | 711.79 | 4,326.74 | −1,769.05 | 2,557.69 | 13,071.45 |
| #3854 BTCUSDT | 1 | 0 | −1.28 | 4.12 | −5.40 | 0.00 | −5.40 | 5.40 |

Values are in USDT. The period, assumptions and drawdown basis for each scope are recorded in its evidence. The spot replay's marked drawdown was 5.65122143 USDT.

## Pending scopes

- **#2823, FMZ RSI and SuperTrend.** The native screenshot proves 50,000 USDT starting assets, the exact terminal price-bar window and an open ending position. A legacy four-day merge can expose later information to earlier chart bars. Native fill-level results and causal closed scores remain unverified. [Evidence and reproduction](round85-2823/README.md)
- **#3190, FMZ rate of change.** The public one-entry account matches the inferred archived entry and size. Its marked drawdown rounds to 20.088% under the reconstructed daily sampling clock. The position remains open and part of the venue funding marks are unavailable. [Evidence and reproduction](round85-3190/README.md)
- **#4774, FMZ Extremum.** Six plotted weekly ranges independently match Thursday 00:00 UTC boundaries in the Binance 15-minute and 1-hour archives. The previously tested Monday convention matches both levels once. The exact short input, zero-size handling and native fills remain unresolved. [Evidence and reproduction](round85-4774/README.md)
- **#6166, OKX autocallable fixed coupon.** Official index data support eight early calls under illustrated ratios over 63 hypothetical periods. The fixed 99,000 threshold has zero early calls. A dated accepted note and its actual payout remain unverified. [Evidence and reproduction](round85-6166/reproduce6166.md)

## Verification

The [coverage audit](remaining-backtest-round85-coverage.json) accounts for all 56 cases pending at the start of the round. The project suite passed 342 tests and 89 subtests. Both Delta Demo entry holds were present.
