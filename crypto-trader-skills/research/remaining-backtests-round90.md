# Remaining strategy backtests, round 90

Two strategies gained verified BTC and ETH scopes. Of the original 785 cases, **437 have tested scopes, 304 have documented exclusions, and 44 remain pending**. The workbook gained four result rows and now includes 5,789 tested catalogue entries.

## Tested scopes

- **#4098, multi-timeframe trend tracking.** The source-derived BTC replay matches all 370 readable publisher exposure samples, 218 fill events, gross P&L and simulator commission. The publisher's reported return differs from the modeled funding reconciliation by 0.0991 USDT. The workbook uses a common 0.05% per-side fee and historical funding for BTC and the same-settings ETH replay. [Evidence and reproduction](round90-4098/reproduce4098.md)
- **#5004, HatiKO envelope.** The original source rules were replayed against official Binance trade-through and top-of-book evidence in the publisher's saved window. A verifier reconciles 22 modeled fills and 1,440 hour-end equity points. The original FMZ broker ledger remains unresolved. The historical model charges 0.02% maker and 0.05% taker fees and includes historical funding. [Evidence and reproduction](round90-5004/fmz-native-round90-5004-author-signed-matching.md)

| Scope | Net wins / closes | Gross P&L | Fees | After fees | Funding | Net P&L | Closed net drawdown |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| #4098 BTCUSDT | 56 / 109 | 13,626.28 | 3,258.82 | 10,367.47 | −1,113.78 | 9,253.68 | 6,731.82 |
| #4098 ETHUSDT | 60 / 114 | 577.37 | 208.53 | 368.84 | −64.66 | 304.18 | 359.23 |
| #5004 BTCUSDT | 4 / 6 | 1,013.14 | 165.60 | 847.54 | +14.74 | 862.29 | 2,059.99 |
| #5004 ETHUSDT | 4 / 5 | 1,105.55 | 113.79 | 991.76 | +54.50 | 1,046.26 | 736.45 |

All amounts are in USDT and all four scopes finish flat. HatiKO's hourly mark-to-market drawdown is 12.73% on BTC and 2.77% on ETH, separate from the closed drawdown in the table.

## Pending scopes

- **#2954, ZigZag trend following.** The final 2.336 BTC long, 10× margin basis, and 18,838.101 USDT entry reconcile against the official minute open. The implied mark price occurs in the public tape after the displayed update. The earlier trade ledger, short override and weekly clock remain unresolved. [Evidence and reproduction](round90-2954/README.md)
- **#4699, variance reversion.** The exact 24-day TradingView put/call input was recovered. Sixteen sessions differ from Cboe after two-decimal rounding. The original stock-index chart verifies the response under several equivalent after-close delays, leaving the 24/7 crypto release time and closed fills unresolved. [Evidence and reproduction](round90-4699/README.md)

## Verification

The [coverage audit](remaining-backtest-round90-coverage.json) accounts for all 46 cases pending at the start. The project test suite passed 342 tests and 89 subtests. Both Delta Demo entry holds were present.
