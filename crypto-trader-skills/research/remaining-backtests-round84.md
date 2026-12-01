# Remaining strategy backtests, round 84

One strategy gained a scored historical scope and four pending cases gained verified evidence. Of the original 785 cases, **425 have tested scopes, 304 have documented exclusions, and 56 remain pending**. The workbook gained one result row and now includes 5,777 tested catalogue entries.

## Tested scope

- **#1847, FMZ legacy spot reversal.** A fixed Binance BTC/USDT replay restored the initial BTC inventory and cleared all orders at 10:02:16.700 UTC. Across 85 modeled receipts, gross P&L was **+10.79824284 USDT**, modeled fees were **47.67265470 USDT**, and net P&L and closed drawdown were **−36.87441186 USDT** and **36.87441186 USDT** respectively. All three later slots stopped on insufficiently matched historical order book depth and retained inventory. The replay records order timing, cash and inventory checks, and modeled venue rules. The original 2014 deployment is unmeasured. [Evidence and reproduction](round84-legacy1847/README.md)

## Pending scopes

- **#6162, Bybit BTC Buy Low.** A dated historical page shows 15 offers at one expiry. The model reproduces the issuer preview's 0.00155250 BTC conditional payout. The exact product fixing, applied rate and credited settlement remain unverified. [Evidence and reproduction](round84-buy6162/README.md)
- **#6163, Bybit ETH Sell High.** Two dated historical issuer references specify different settlement pricing rules. Eight historical Uniswap snapshots were independently verified. The participant's approximate USDT payout lacks a matchable order and credit. [Evidence and reproduction](round84-sell6163/README.md)
- **#6165, OKX BTC knock-in fixed coupon.** Three issuer endpoints agree on 91 public option fixings, with 34 independent minute-window checks. The public benchmark gives a modeled 71,610.21 USDT principal value before coupons on an illustrative converted notional. The accepted note and payment credits remain missing. [Evidence and reproduction](round84-knockin6165/reproduce6165.md)
- **#6175, Luxor Bitcoin hashprice hedge.** The 122 published fixings reproduce the +0.06362368 BTC price-difference leg. The overlap with the aggregate dashboard cannot be linked to an individual remittance from public fields. Contract delivery class, credited cash and costs remain unverified. [Evidence and reproduction](round84-luxor6175/README.md)

## Verification

The [coverage audit](remaining-backtest-round84-coverage.json) accounts for all 57 cases pending at the start of the round. The project suite passed 342 tests and 89 subtests. Both Delta Demo entry holds were present.
