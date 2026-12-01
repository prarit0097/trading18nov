# Remaining BTC and ETH backtests, round 58

Three strategies gained verified historical results and one pending case gained component-level evidence. Of the original 785 entries, 365 have tested scopes, 293 have documented exclusions and 127 remain pending. The full catalogue contains 5,717 tested strategies. Seven rows were added to the original `stratergies.xlsx`.

| Strategy and scenario | Closed | Gross P&L | Modeled fees | Net P&L | Net wins | Closed-equity drawdown |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| #30 Binance and Huobi BTCUSDT paired spot orders | 1,401 | +367.00482154 USDT | 4,033.61668829 USDT | −3,666.61186674 USDT | 5 of 1,401 | 3,666.61186674 USDT |
| #985 OKX BTC-USD-210326 January 1 and February 1, two rows | 0 in each | 0 BTC | 0 BTC | 0 BTC | No closes | 0 BTC |
| #985 OKX BTC-USD-210326 March 1, conditional on warm records | 4 | +0.000079043941 BTC | 0.000008110179 BTC | +0.000070933762 BTC | 4 of 4 | 0 BTC |
| #1313 Bybit BTCUSDT spot, strict observed tick | 0 | 0 USDT | 0 USDT | 0 USDT | No closes | 0 USDT |
| #1313 Bybit BTCUSDT spot, adapter rounds down | 3 | −146.61666030 USDT | 563.49906350 USDT | −710.11572380 USDT | 0 of 3 | 710.11572380 USDT |
| #1313 Bybit ETHUSDT spot, strict observed tick | 1,251 | +139.69494940 USDT | 48.05887152 USDT | +91.63607788 USDT | 856 of 1,251 | 54.83085887 USDT |

## Scope of the results

- **#30.** The unchanged FMZ code ran on Binance and Huobi BTCUSDT spot on September 1, 2021. The author left the date and venues open. Both replays produced the same receipt. Separate verification matched all 576,000 quote polls, 3,261 L2 crossing fill records and 204 signed trade records corresponding to 239 resting fills. All paired orders finished within the window. Marked drawdown was 3,682.26246674 USDT. [Results, market files and verification](fmz-native-round58-30-dual-venue-spot.json) · [Original FMZ source](https://www.fmz.com/strategy/113278)
- **#985.** Three flat-start 12:00–23:00 UTC windows used the exact inverse quarterly contract and the strategy's forming-H1 signals at 15-minute polls. The source requires at least 100 H1 records to run. The exact pre-window bars were unavailable. An observed reset in the directional counters made all 132 scored poll decisions independent of earlier prices given that record-count gate. Four divergent synthetic warm starts reproduced the same decisions, and observed-history-only starts stopped at the gate. March's eight one-contract orders each matched causal displayed size and a separate quote. Maximum marked drawdown was 0.000138426457 BTC. Continuous deployment and exact historical warmup remain unverified. [Results, provenance and assumptions](fmz-native-round58-985-okex-td-quarter.json) · [Directional counter certificate](okx985-round58/td985-phase-certificate.json)
- **#1313.** The unchanged 41.8% rebalancer used one-minute observations on recorded Bybit BTCUSDT and ETHUSDT spot tapes from April 29 to May 2, 2025. Each scenario started with 50,000 USDT and four base units. Exchange-model assumptions include a 5 USDT minimum, a 0.20% fee per fill, immediate matching against displayed depth and immediate cancellation of remaining size. The published 0.01 price offset produced off-tick requests at all 5,518 strict BTC polls. A separate rounding-down sensitivity filled three BTC sells, each partially before cancellation. Strict ETH filled 2,509 orders, including seven canceled partial fills that the source omitted from its own balance. All depth snapshots, latest prints, order decisions and fill balances were independently reconstructed. The ETH result is for 1,251 FIFO sale closes. The scenario ended with 1,258 outstanding purchase lots and marked P&L of +456.03519987 USDT, including held inventory and all 95.39756733 USDT in modeled fees. The BTC strict case earned zero on closed trades and showed +8,740 USDT of marked appreciation on seeded holdings. [Results, source checks and data hashes](fmz-native-round58-1313-spot-allocation.json) · [Original FMZ source](https://www.fmz.com/strategy/10744)

## Pending evidence

- **#6171.** Base receipts verify four canonical GammaSwap WETH/USDC straddles with full repayments and two separate Aerodrome WETH/USDC full-range LP round trips. The first eight GammaSwap loan owners had zero direct shares of the exact LP or its gauge before opening and at all six checked terminal exits. Both verified LP owners differ from all eight borrowers. The combined hedge remains pending until both legs can be linked across sizing, holding period and settlement. [Scope and findings](nonpine-round58-gammaswap-6171.json) · [Historical component evidence](gammaswap-6171-component-evidence.json)

## Verification

This release starts from GitHub main at `96e774d4982da1673e80d6e3137ce880e0916536`. The [coverage audit](remaining-backtest-round58-coverage.json) records report hashes and decisions for all 130 cases pending at the start. Verification compared the original and updated workbook's result rows, catalogue statuses and table ranges. The suite passed 342 tests and 89 subtests. Both Delta Demo entry holds were present.
