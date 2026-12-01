# Remaining strategy backtests, round 92

One strategy gained verified BTC and ETH scopes. Of the original 785 cases, **441 have tested scopes, 304 have documented exclusions, and 40 remain pending**. The workbook gained two results and now includes 5,793 tested catalogue entries.

## Tested scope

**#3828, regression and dynamic price bands.** Using the same Binance perpetual for the FMZ `SWAP` factor matches 338 publisher chart samples within two pixels. The reconstructed four BTC fills reproduce the published gross P&L and commissions exactly. Published BTC estimated return differs by 0.0583 USDT from the funding-based reconstruction. Both markets use the same bracket and modeled simulator fill rules. [Evidence and reproduction](round92-3828/README.md)

| Scope | Net wins / closes | Gross P&L | Fees | After fees | Funding | Net P&L | Closed net drawdown |
|---|---:|---:|---:|---:|---:|---:|---:|
| BTCUSDT | 1 / 2 | 1,162.97 | 123.37 | 1,039.60 | +112.03 | 1,151.63 | 3,950.86 |
| ETHUSDT | 0 / 1 | −3,381.90 | 58.98 | −3,440.88 | −9.70 | −3,450.58 | 3,450.58 |

All amounts are in USDT. Both scopes finish flat. The BTC peak-relative closed drawdown of 7.170% matches the publisher's displayed precision. The workbook percentages use the 49,999 USDT starting seed.

## Pending scopes

- **#2248, dual-track momentum.** The publisher's BTC opening price, terminal valuation and most of the signed funding adjustment reconcile to Binance. The published short has no closed trade. The separate public WTI reference delays the entry across all tested clocks and leaves the hosted `USOIL` feed unverified. [Evidence and reproduction](round92-2248/reproduce2248.md)
- **#4629, index hedge.** The tested source still reaches its order logic below the 80% equity-stop threshold. Archived quote replays generate ETH order intents and show how latency reduces displayed available size. The exact deployment and filled round trips remain unverified. [Evidence and reproduction](round92-4629/reproduce4629.md)

## Verification

The [coverage audit](remaining-backtest-round92-coverage.json) accounts for all 41 cases pending at the start. The project test suite passed 342 tests and 89 subtests. Both Delta Demo entry holds were present.
