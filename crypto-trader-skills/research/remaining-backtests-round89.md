# Remaining strategy backtests, round 89

Two strategies gained verified BTC and ETH scopes. Of the original 785 cases, **435 have tested scopes, 304 have documented exclusions, and 46 remain pending**. The workbook gained four result rows and now includes 5,787 tested catalogue entries.

## Tested scopes

- **#3190, rate of change.** The author published a daily Bitstamp BTCUSD simulation. The independent replay matches all 56 fills and 33 closed positions, including fees and cash. A second engine verifies 61 fills and 39 closes on the ETHUSD transfer. Both scopes use the authored rules and 0.18% fees, with three ticks of simulator slippage included in fill prices. These spot-reference simulations allow shorts without modeling borrowing costs. The FMZ Binance perpetual fork uses different settings and its recovered native run has zero closes. [Evidence and reproduction](round89-3190/README.md)
- **#4111, Drexel.** The causal four-hour replay preserves the FMZ entry and exit calls and evaluates daily highs and lows once the data is available. An independent ledger reconciles all lots with Binance archives. It uses modeled 0.05% fees per side and historical funding, with the official hourly mark open as the charge price proxy. Different daily clocks give materially different performance. Original FMZ order timing remains unverified. [Evidence and reproduction](round89-4111/README.md)

| Scope | Net wins / closes | Gross P&L | Fees | After fees | Funding | Net P&L | Closed net drawdown |
|---|---:|---:|---:|---:|---:|---:|---:|
| #3190 BTCUSD | 10 / 33 | 25,892.60 | 460.96 | 25,431.64 | 0.00 | 25,431.64 | 1,644.73 |
| #3190 ETHUSD | 11 / 39 | 10,585.29 | 513.29 | 10,072.00 | 0.00 | 10,072.00 | 2,222.68 |
| #4111 BTCUSDT | 15 / 18 | 8,606.80 | 711.77 | 7,895.03 | −374.52 | 7,520.51 | 781.15 |
| #4111 ETHUSDT | 6 / 12 | 173.31 | 25.39 | 147.92 | −19.50 | 128.42 | 81.41 |

The rate-of-change rows use USD. The Drexel rows use USDT. All four scopes have one open lot kept outside the closed results. The workbook drawdown percentage divides the reported amount by starting capital. Rate-of-change peak-relative closed drawdowns are 32.64% for BTC and 29.14% for ETH.

## Pending scopes

- **#2823, RSI and Supertrend.** The publisher's five exposure spans and first-short size reduction constrain the funding estimate. Public rate and mark data put the −299.60 USDT residual within the plausible range. Tested clocks still fail to match all visible entry dates. [Evidence and reproduction](round89-2823/reproduce2823.md)
- **#5004, moving-average envelope.** The recovered author revision matches the executable FMZ source with the 50,000 USDT capital override. The published activity bins and first equity plateau differ from the three tested broker branches. The archive documents these differences and leaves performance unscored. [Evidence and reproduction](round89-5004/fmz-native-round89-5004-lineage-broker.md)

## Verification

The [coverage audit](remaining-backtest-round89-coverage.json) accounts for all 48 cases pending at the start. The project test suite passed 342 tests and 89 subtests. Both Delta Demo entry holds were present.
