# Remaining BTC and ETH backtests, round 55

Round 55 verified four strategy scopes and documented two source-backed exclusions. Of the original 785 entries, 354 have tested scopes, 292 have documented exclusions and 139 remain pending. The full catalogue contains 5,706 tested strategies. Seven performance rows were added to the original workbook.

## Verified historical scopes

| Strategy and scope | Closed cycles or orders | Gross P&L | Fees on closes | Net P&L | Net wins | Max closed-equity drawdown |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| #2490 OKX inverse BTC swap, June 1, 2021 | 14 | −0.00732405 BTC | 0.00294558 BTC | −0.01026963 BTC | 2 of 14 | 0.01026963 BTC |
| #2490 OKX inverse BTC swap, July 1, 2021 | 7 | +0.00106101 BTC | 0.00159175 BTC | −0.00053074 BTC | 2 of 7 | 0.00191139 BTC |
| #5195 Huobi BTCUSDT grid, buy-first | 102 | +24.36247010 USDT | 959.69219247 USDT | −935.32972237 USDT | 0 of 102 | 935.32972237 USDT |
| #5195 Huobi BTCUSDT grid, sell-first | 97 | +27.08030880 USDT | 912.81443769 USDT | −885.73412889 USDT | 0 of 97 | 885.73412889 USDT |
| #5631 Binance USD-M BTCUSDT, first seed | 1 | +0.13500000 USDT | 0.46643250 USDT | −0.33143250 USDT | 0 of 1 | 0.33143250 USDT |
| #5631 Binance USD-M BTCUSDT, second seed | 40 | +0.85556000 USDT | 27.64199413 USDT | −26.78643413 USDT | 0 of 40 | 26.78643413 USDT |
| #6176 Alkimiya August 2024 BTC fee index | 2 | −0.00016031 WBTC | 0.00001798 WBTC | −0.00021131 WBTC | 0 of 2 | 0.00021131 WBTC |

- **#2490.** The original five-minute source and 100-contract amount ran on two complete five-hour windows inside the author's saved dates. The modeled account starts with 1 BTC and separate long and short sides at 1×. Crossing limits consume causal L2 size. Resting remainders require observed opposite signed prints strictly through the limit. Historical private queue ranks are unobservable. Independent checks match all 46 orders, 117 fill slices and 36,002 account marks. A second check matches 108,004 sampled raw quotes and derivative values and confirms no funding event in either window. June ended with 200 short contracts. July ended with 68 long and 100 short contracts and 68 contracts pending. Marked net P&L was −0.00740885 and +0.00136275 BTC, respectively. The table counts closing orders with an executed reduction, including partial fills. [Replay](fmz-native-round55-2490-inverse-swap.json) · [Signed trades and L2 audit](fmz-native-round55-2490-raw-audit.json) · [Quote, mark and funding audit](fmz-native-round55-2490-raw-quote-mark-audit.json)
- **#5195.** The legacy JavaScript and two documented starting modes ran on the same Huobi BTCUSDT session, September 1, 2021, with 50,000 USDT, 3 BTC and modeled fees of 0.10% each side. All 199 closed grid cycles were profitable before fees and all lost after fees. The verifier reconciles raw depth, signed prints and the exact order IDs assigned to each pair of legs. The older publisher window needs additional archive access. [Huobi grid replay](fmz-native-round55-5195-huobi-grid.json)
- **#5631.** Two deterministic random seeds ran on a recorded Binance BTCUSDT perpetual window on January 1, 2022 from 01:00 to 03:00 UTC with explicit hedge mode, modeled collateral and fee rates, and no funding event. Precision-truncated and wrong-sided quantity failures reproduce under these assumptions. The two runs end with 0.004 BTC short and 0.018 BTC long, respectively. Closed-side performance in the table is separate from the open exposure and marked results recorded in the evidence. [Perpetual partial-fill replay](fmz-native-round55-5631-btcperp.json)
- **#6176.** Two Ethereum-mainnet fills and their exact WBTC redemptions reconcile for one wallet in one BTC transaction-fee-index pool. Both positions overlapped. Direct on-chain fees produce −0.00017829 WBTC after protocol fees. Exact native gas was 0.000686110393588596 ETH. A prior-block Chainlink conversion values it at about 0.00003302 WBTC and produces the net figure in the table. The WBTC/BTC input was approximately 8.8 to 12.45 hours old. The reported drawdown uses the closed legs and committed sample capital. This settlement sample supports those two observations only. [Settlement and valuation evidence](nonpine-round55-alkimiya-6176.json) · [Public receipts](alkimiya-round55-6176-receipts.json)

## Exact-scope exclusions and remaining blockers

- **#4924.** The pinned source exits immediately in offline virtual mode. Two isolated controls using live-shaped host inputs fail before orders, including an uninitialized account access and a missing BTC trade-information key. The exclusion covers the distributed archived source. [Startup audit](fmz-native-round55-4924-startup.json)
- **#4763.** The sole verified author preset routes AP101 into the published template chain. The exact contract is CZCE fresh apple futures. The checked publication supplies no BTC or ETH preset. [Contract and publisher audit](fmz-round55-4763-4756-scope-evidence.json)
- **#4756.** The saved BTC preset constructs an invalid liquidation symbol and fails to bind the BTC collateral wallet. Same-day archives establish distinct coin-margined and USDT-margined liquidation streams. The intended stream, settlement and original order behavior still need provenance. [Input audit](fmz-round55-4763-4756-scope-evidence.json)
- **#5974 and #5985.** The exact example's order queue is disconnected from its pinned native backtester. The stat-arbitrage controller requires two synchronized markets, while the engine publishes a single configured market. These cases remain pending without historical fill results. [Native framework checks](hummingbot-round55-native-paths.json)

## Verification

The release compares the workbook against the round 54 GitHub checkpoint `faadfead5a824f2af1b283c2faed2a39d9ccc645`. [Coverage audit](remaining-backtest-round55-coverage.json) records each reviewed status, the remaining IDs, the report digests and workbook checks. The suite passed 342 tests and 89 subtests. Both Delta Demo entry holds were present.

Three research agents can run alongside the coordinating agent in this session. As an agent finishes, its slot goes to the next independent case. Agents work in separate scratch folders. The coordinating agent reconciles their evidence, verifies the published workbook and checks the shared 15% weekly and 10% reported five-hour reserves before starting another substantial wave.
