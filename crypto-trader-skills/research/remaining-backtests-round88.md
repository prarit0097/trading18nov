# Remaining strategy backtests, round 88

One strategy gained reproducible BTC and ETH scopes. Of the original 785 cases, **433 have tested scopes, 304 have documented exclusions, and 48 remain pending**. The workbook gained two result rows and now includes 5,785 tested catalogue entries.

## Tested scope

**#5530, FMZ Inverse Fisher RSI.** A causal warmup matches all 368 readable BTC position samples on the publisher chart. With a 0.001 USDT quote offset and 0.01% commission, the native BTC reconstruction matches 133 fill legs, gross P&L, commission and final margin. The original estimated-return accounting remains unresolved. The consistently costed BTC and ETH study uses next-day opens, 0.05% per-side fees, and historical funding. When the exchange omits the funding mark, the model uses the official hourly mark open. The stated threshold and numeric Boolean interpretations give the same tested signals on both assets. [Evidence and reproduction](round88-5530/README.md)

| Scope | Net wins / closes | Gross P&L | Fees | After fees | Funding | Net P&L | Closed net drawdown |
|---|---:|---:|---:|---:|---:|---:|---:|
| BTCUSDT | 18 / 66 | 5,073.10 | 1,750.63 | 3,322.47 | −531.27 | 2,791.20 | 9,826.87 |
| ETHUSDT | 16 / 77 | −1,032.21 | 129.87 | −1,162.08 | −36.81 | −1,198.90 | 1,577.23 |

Amounts are in USDT. Closed net drawdown is 19.65% and 3.15% of the respective 50,000 USDT starting capital. Both results leave one open lot marked separately. A one-hour modeled fill delay changes BTC net P&L to −695.92 USDT.

## Pending scopes

- **#1985, dual moving average Supertrend.** The source and clock are verified. The publisher plot shows 182 trade activity units, while three clock-matched BTC controls produce 116 to 136 transactions. The original host Supertrend clock and fills remain open. [Evidence and reproduction](round88-1985/README.md)
- **#3845, multifactor trend.** The publisher shows one BTC short with zero closes. The regulator daily natural gas control would have blocked the observed entry. The original NGAS provider, four-hour history and merge settings remain unavailable. [Evidence and reproduction](round88-3845/reproduce3845.md)
- **#5211, multi-stage MACD.** The first visible net equity step distinguishes the publisher run from tested partial-exit controls. A rate near 0.01% fits the order amounts. Public funding for the marker windows fails to reconcile the +3.03 USDT accounting residual. Exact fee settings, fills and amendment rules remain missing. [Evidence and reproduction](round88-5211/reproduce5211.md)

## Verification

The [coverage audit](remaining-backtest-round88-coverage.json) accounts for all 49 cases pending at the start of the round. The project suite passed 342 tests and 89 subtests. Both Delta Demo entry holds were present.
