# Remaining strategy backtests, round 77

Two strategies gained scored historical scopes. One became a documented standalone exclusion. Of the original 785 cases, **412 have tested scopes, 303 have documented exclusions and 70 remain pending**. The original workbook gained two result rows and now includes 5,764 tested catalogue entries.

## Tested scopes

- **#5987, Hummingbot D-Man Maker V2.** The 2,000 USDT ETH configuration completed two source take-profit exits during one logged high-movement window under the fixed 1-second transport model. Gross P&L was **+2.62561 USDT**, fees were **0.090368723 USDT** and net P&L was **+2.535241277 USDT**. Closed drawdown was zero and marked drawdown was 2.38839244 USDT. The parallel 250 ms run could not close one 0.043 ETH position using the first level alone because it showed 0.011 ETH. The results are specific to the execution assumptions and selected window. [Reproduction and receipts](round77-dman5987/README.md)
- **#5995, Hummingbot V1 liquidity mining.** One matched 0.0001 BTC spot rotation recorded **−0.00796 USDT gross**, **0.0125908328967174 USDT fees** and **−0.0205508328967174 USDT net**. Closed drawdown equals the net loss. The workbook records 0.000049010696 BTC of additional inventory as unsettled. Campaign rewards remain unverified. [Reproduction and receipts](round77-mining5995/README.md)

## Documented exclusion

- **#117, FMZ BTCUSDT executor.** The original 2021 code and its FMZ copy take directional commands from an external service. The local code specifies order execution rules. Public notices describe eight announced trading pairs, and the actual strategy signals, fills and costs remain unavailable. The workbook leaves scores blank. [Source chain and archived notices](round77-framework117/README.md)

## Pending scopes

- **#6165, OKX fixed-coupon BTC knock-in.** The literal terms from the published illustration imply 97 BTC-USDT and 110 BTC-USD delivery cases across 180 historical start dates. Scaling the thresholds to each entry's index produces zero under either index. Dated acceptance terms, coupon and settlement evidence are still missing. [Evidence and payoff checks](round77-knockin6165/README.md)
- **#6166, OKX fixed-coupon autocallable.** All 208 checked calendar days on both official index series remained below the illustrative 99,000 call level. The dated ticket and credited principal and coupon are still missing, so the workbook leaves scores blank. [Evidence and payoff checks](round77-autocall6166/README.md)

## Verification

The [coverage audit](remaining-backtest-round77-coverage.json) accounts for all 73 pending cases at the start and records the five updated decisions. The trades, fees and drawdown were independently checked. The repository suite passed 342 tests and 89 subtests. Both Delta Demo entry holds were present.
