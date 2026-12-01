# Remaining strategy backtests, round 82

Two strategies gained scored historical scopes and three pending cases gained independently verified evidence. Of the original 785 cases, **422 have tested scopes, 304 have documented exclusions, and 59 remain pending**. The workbook gained two result rows and now includes 5,774 tested catalogue entries.

## Tested scopes

- **#6010, OctoBot spot market making.** On the archived BTC/USDT session, 15 newly acquired orders were fully disposed of and none made a net profit. They lost **3,221.44662811 USDT gross** and **3,682.36772849 USDT after fees**. The full marked portfolio fell by 5,580.98432490 USDT, with 12,642.65192255 USDT peak-to-trough drawdown. The replay ran the original distribution, producer and consumer in an offline host with serialized order plans. Every fill was checked against an official print. Seed inventory lacks acquisition costs. The replay ended with 2.501685268 BTC across three incomplete acquisitions and six open orders. [Evidence and reproduction](round82-octo6010/README.md)
- **#5990, Hummingbot AMM arbitrage.** One historical 1 ETH-equivalent replay on an explicitly configured Uniswap V2 and Binance route produced **+6.654920 USDT gross** and **−1.25639180 USDT after 7.91131180 USDT in modeled costs**. Closed drawdown was 1.25639180 USDT. The replay checked the Router02 amount at the modeled next block and verified all ten consumed Binance bid levels in archived exchange messages. Block inclusion, receipt timing and gas are modeled. The upstream Binance and Balancer startup fixture remains unscored. [Evidence and reproduction](round82-amm5990/README.md)

## Pending scopes

- **#1201, FMZ Argus news strategy.** Fourteen checks verified timing and order behavior. The publisher chart had 22 activity bins and 19 side blocks. The original hourly scores and publication availability are missing, so historical signals and fills remain unverified. [Evidence and reproduction](round82-argos1201/README.md)
- **#642, FMZ OKEx weekly futures hedge.** None of 67 fresh comparisons reached the original 1.5% trigger in the recovered 15-minute retrospective data. Native market records verified observations on both sides of expiry. The rollover behavior and historical cash settlement remain unresolved. [Evidence and reproduction](round82-carry642/README.md)
- **#4650, FMZ Pine stop and target orders.** A fixed completed-day threshold was crossed on the BTC tape, and its causal rolling counterpart was never crossed. ETH crossed both at different times. An independent integer-price verifier checked the thresholds against 2,516,933 prints. The captured 2023 planner's interpretation of the two literal zero-quantity orders remains unresolved. [Evidence and reproduction](round82-pine4650/README.md)

## Verification

The [coverage audit](remaining-backtest-round82-coverage.json) accounts for all 61 cases pending at the start of the round. The repository suite passed 342 tests and 89 subtests. Both Delta Demo entry holds were present.
