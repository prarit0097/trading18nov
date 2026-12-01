# Remaining strategy backtests, round 87

Two strategies gained reproducible historical scopes. Of the original 785 cases, **432 have tested scopes, 304 have documented exclusions, and 49 remain pending**. The workbook gained four result rows and now includes 5,784 tested catalogue entries.

## Tested scopes

- **#2326, FMZ breakout confirmation.** The portable profile uses hourly closing prices and the current UTC daily open. Independent models reconcile 183 closed lots with next-hour open fills, modeled 0.05% taker fees and archived funding. The original 370-minute hosted calculation remains unresolved. BTC net P&L turns negative with 5 basis points of additional adverse slippage per fill. [Evidence and reproduction](round87-2326/README.md)
- **#3281, FMZ multi-timeframe trend.** The developing daily grouping matches all 120 active chart colors. The replay checks 32 modeled orders against same-side public prints and uses modeled 0.01% fees and archived funding. The hosted order ledger remains unavailable. [Evidence and reproduction](round87-3281/README.md)

| Scope | Net wins / closes | Gross P&L | Fees | After fees | Funding | Net P&L | Closed net drawdown |
|---|---:|---:|---:|---:|---:|---:|---:|
| #2326 BTCUSDT | 20 / 86 | 6,084.90 | 3,359.60 | 2,725.30 | −36.39 | 2,688.91 | 2,547.02 |
| #2326 ETHUSDT | 17 / 97 | 86.08 | 206.55 | −120.47 | −3.76 | −124.23 | 258.56 |
| #3281 BTCUSDT | 4 / 9 | −538.94 | 75.44 | −614.38 | +23.90 | −590.48 | 613.99 |
| #3281 ETHUSDT | 2 / 6 | −19.80 | 2.84 | −22.64 | +1.93 | −20.71 | 25.44 |

Amounts are in USDT. All four scopes ended with one open lot that is marked separately from closed P&L and drawdown.

## Pending scopes

- **#4111, Drexel.** The original source, FMZ source changes and terminal chart clock are verified. Two BTC archive discrepancies and materially different daily signal clocks are documented. The hosted decision and order sequencing remain unresolved. [Evidence and reproduction](round87-4111/README.md)
- **#4855, FMZ Turtle Soup.** Verified mirrors retain the same dependency and a BSV-only sizing dictionary. The pinned runtime returned invalid quantities for the observed 2,915 BTC and ETH entry branches. A matching author helper and settings remain unavailable. [Evidence and reproduction](round87-4855/reproduce4855.md)

## Verification

The [coverage audit](remaining-backtest-round87-coverage.json) accounts for all 51 cases pending at the start. The project suite passed 342 tests and 89 subtests. Both Delta Demo entry holds were present.
