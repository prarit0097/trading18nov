# Remaining BTC and ETH backtests, round 54

Round 54 verified five strategy scopes and documented two source-backed exclusions. Of the original 785 entries, 350 have tested scopes, 290 have documented exclusions and 145 remain pending. The full catalogue now contains 5,702 tested strategies. Six performance rows were added to the original workbook.

## Verified historical scopes

| Strategy and scope | Closed lots | Gross P&L | Fees on closed lots | Net P&L | Net wins | Max closed-equity drawdown |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| #15 later Binance BTCUSDT day | 148 | −707.57663220 USDT | 3,503.17877227 USDT | −4,210.75540447 USDT | 0 of 148 | 4,210.75540447 USDT |
| #5763 BTCUSDT seeded timing run 439041101 | 2,367 | −667.91873270 USDT | 8,371.46302173 USDT | −9,039.38175443 USDT | 1 of 2,367 | 9,039.38175443 USDT |
| #5763 BTCUSDT seeded timing run 795778320 | 2,401 | −610.50600930 USDT | 8,496.60550760 USDT | −9,107.11151690 USDT | 0 of 2,401 | 9,107.11151690 USDT |
| #1126 BTC dated weekly and quarterly hedge | 0 | 0 BTC | 0 BTC | 0 BTC | Undefined | 0 BTC |
| #4679 original TCI on dated BTC quarter | 1 | −0.000045667690 BTC | 0.000000754974 BTC | −0.000046422664 BTC | 0 of 1 | 0.000046422664 BTC |
| #5252 saved BTC confirmed-week opening | 0 | 0 USDT | 0 USDT | 0 USDT | Undefined | 0 USDT |

- **#15 and #5763.** Both unmodified BTC trading sources run on later Binance BTCUSDT data with the same recorded depth day, 10,000 USDT and 1.04 BTC starting inventory, and modeled 0.10% quote fees. The original zero-fee CNY-era performance of #15 remains outside this scope. The #5763 source uses random delays, so both fixed seeds are separately reported. Recorded quote capacity and signed trade quantity support the modeled fills. Independent checks reconcile the source decisions, quote and print witnesses, FIFO closes, fee and mark accounting. [Legacy maker replay](fmz-native-round54-15-legacy-maker.json) · [Harvester replay](fmz-native-round54-5763-harvester.json)
- **#1126.** The original form exposes the two instruments as inputs. BTC inverse quarterly and weekly IDs take the same roles as the saved LTC IDs. Official L2 and signed prints supply the selected September 3 BTC hour. A reconstructed v3 message format feeds the original latest-only read path. Baseline and asymmetric-delay replay both leave ten hedge pairs open. Baseline net marked P&L after modeled fees is −0.00001712367 BTC with 0.00002129341 BTC marked drawdown. The transport control reports its own marks in the evidence. [Calendar hedge](fmz-native-round54-1126-websocket.json)
- **#4679.** The publisher's screenshots identify the original daily and one-minute settings, 3 BTC collateral, 200 ms latency and 0.03% fees per side. The study uses a separate September 2026 window selected to exercise two causal crossovers. The 2019 data window remains unverified. A separate audit reconstructs 84 daily bars and all 41 order-time books from official archives, verifies 38 unfilled cancellations and checks all three filled limits. Marked P&L of +0.00002489448 BTC includes the open long and its fee. It differs from the realized short loss recorded in the workbook. [TCI replay](fmz-native-round54-4679-tci.json) · [Independent raw-market audit](fmz-native-round54-4679-raw-audit.json) · [FMZ tutorial](https://www.fmz.com/digest-topic/4622)
- **#5252.** The archived publisher BTC result displays a sole 1 BTC short and no close. The exact window and Dec 31, 2023 opening price of 42,659.80 USDT reconcile to the causal confirmed-week decision. The one 4.26598 USDT opening fee and matched funding accounting reproduce the displayed wallet against independent Binance prices. Closed P&L and win rate follow zero closes. ETH remains a diagnostic control without publisher execution confirmation. [Publisher-verified BTC scope](fmz-round54-5252-confirmed-week.json)

## Source exclusions and pending evidence

- **#1354.** The pinned example hardcodes the SHFE rb1710 steel-rebar contract and has no order submission API. A connected-host control reaches a null previous-bar error before the plotting loop can proceed. No performance row was added. [Scope audit](fmz-round54-1354-fixed-rebar-exclusion.json) · [SHFE annual contract statistics](https://www.shfe.com.cn/upload/20181108/1541637087633.pdf#page=41)
- **#4735.** The downloaded publication contains only two log calls and an invocation of an unpublished strategy template. The original publisher describes the actual strategy as confidential. The referenced dependency has no public executable artifact in the checked routes or pinned archive. This exclusion applies to the distributed wrapper and can be reconsidered with an authorized complete export. [Wrapper audit](fmz-round54-4735-confidential-wrapper-exclusion.json)
- **#2954 and #4650.** Checksummed historical data confirm the publisher chart cutoffs. The observed short fills and named stop transactions require exact active settings, sizing or order-lifecycle behavior that the archived diagnostics cannot establish. Both remain pending. [Publisher receipt audit](fmz-round54-2954-4650-publisher-evidence.json)

## Verification

The original workbook was compared with GitHub main at 85c4c47734482aa52f3bf5b6e51d8194e42d5347 before editing. All prior performance rows, 152 reviewed coverage addresses and the final table structure were checked. The display keeps two decimal places for the new win rates that would otherwise round to 0.0%. The suite passed 342 tests and 89 subtests. Both Delta Demo entry holds were present. Research artifacts include individual matching assumptions and proof hashes.

Available parallel agent slots were reused as lanes finished. New agents independently checked raw derivative fills, verified the source exclusions, and started a separate framework research lane. The project rule book records the same rotation for subsequent rounds, subject to the existing weekly quota pause rule.
