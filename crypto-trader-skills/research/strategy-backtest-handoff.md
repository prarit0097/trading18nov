# Strategy backtest handoff

The requested cutoff for Codex work is **2 December 2026 at 10:00 p.m. IST (16:30 UTC)**.

## Checkpoint

The original backlog had 785 entries. The workbook marks **469 tested, 304 excluded with a recorded reason, and 12 pending (1.53%)** within that exact list. The excluded entries include standalone utilities, examples, and duplicates. Tested entries include documented alternate historical scopes and verified no-trade cases. The workbook covers 6,184 catalogue entries, including 5,821 tested and 351 excluded or represented by existing reports. Rounds 157 and 158 added verified results for four strategies. Round 157 added three Exness and Binance BTCUSDT historical simulations. Round 158 verified one completed Ribbon ETH autocall on Ethereum mainnet. The original FMZ and OKX executions for these alternate scopes remain unresolved.

- [Workbook](../outputs/01a1df70-6789-76b0-9431-f0c905a7987a/stratergies.xlsx)
- [Original 785-entry cohort](remaining-backtest-round6-coverage.json)
- [Round 159 audit and pending strategy IDs](remaining-backtest-round159-coverage.json)
- [Round 158 audit and decision history](remaining-backtest-round158-coverage.json)
- [Round 157 audit and decision history](remaining-backtest-round157-coverage.json)
- [Round 156 audit and decision history](remaining-backtest-round156-coverage.json)
- [Round 155 audit](remaining-backtest-round155-coverage.json)

Both project Delta Demo entry holds were enabled during the research. The cutoff handoff includes the latest workbook and the source boundaries for the remaining items. Start further work from a verified GitHub main checkout and keep Delta Demo entries paused.

## Verified historical simulations

**#6166 Ribbon ETH autocall.** One completed Ethereum vault round returned 10,100 USDC on a 10,000 USDC deposit. Opyn recorded 1,856.62 USD at the first observation and 1,991.4399 USD at maturity, against a starting reference of 1,891.51 USD and a 1,607.7835 USD put strike. Five buyer actions paid 0.014328591153508196 ETH in gas. Valuing gas at the preceding traded Binance ETH/USDC minute closes gives 27.56 USDC in costs and 72.44 USDC net. Principal carrying-value drawdown was 23.14 USDC, or 0.2314%. The daily value of the full contract was unavailable. This result covers the Ribbon contract. The depositor's corporate identity and the original OKX execution remain unverified. [Mainnet reconciliation](round158-ribbon/round158-6166-ribbon-eth-autocall.json) · [Independent gas and transfer check](round158-ribbon/independent-ribbon-rpc-and-cost.json)

The following Round 157 simulations used published Pine v2 rules with confirmed higher-timeframe Exness bid candles. Opening-time historical merges were assessed as a timing diagnostic. The full windows use 1 BTC per position, 50,000 USDT starting equity, 5.9 basis points commission plus 3 basis points modeled slippage per side, and historical Binance funding. The latest position remained open in every run.

| ID | Closed trades | Net winners | Gross P&L | Fee-only P&L | Net P&L | Marked drawdown |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 1013 | 4 | 1 | −4,767.70 USDT | −4,900.51 USDT | −5,000.09 USDT | 14.06% |
| 2248 | 3 | 0 | −3,323.50 USDT | −3,454.36 USDT | −3,263.93 USDT | 9.44% |
| 4021 | 7 | 4 | −823.30 USDT | −1,050.87 USDT | −1,283.36 USDT | 9.58% |

The archived inputs, cost and delay sensitivities, simulated funding, and full close ledgers are saved with the replay. [Complete Round 157 results](round157-energy/round157-energy-replay.json) · [Independent oil ledger](round157-energy/round157-oil-btc-cost-audit.json) · [Independent gas ledger](round157-energy/independent-4021-btc-ledger.json)

**#6163 Bybit ETH Sell High.** The 0.009 ETH simulated subscription retained ETH and earned 0.000075237093 ETH before rounding. The mark at maturity gives a 0.050639 USDT loss before and after standard fees, with 3.2998% underlying spot-mark drawdown. The later scheduled-credit mark gives a 0.057356 USDT gain using the same modeled payout. The workbook scores one scenario at maturity. [Replay, valuation conventions and source evidence](round154-bybit/round154-6163-historical-quote-simulation.json)

**#6162 Bybit BTC Buy Low.** One 100-USDT issuer illustration at 61,000 and displayed 119.25% APR was replayed against July Bybit spot. All observed prices stayed above strike. Retaining USDT at maturity earned 0.326712 USDT in the modeled zero-separate-charge case. Principal-only USDT drawdown was 0%. The publication shows an illustration, with the historical account and fee posting unverified. The separate December API variant still needs its actual quote refresh and fixing. [Manual replay](round155-bybit/round155-6162-bybit-manual-buy-low-simulation.json) · [December refresh evidence](round155-bybit/round154-6162-prior-quote-refresh-boundary.json)

**#3845 Multifactor Driven Trend.** The unchanged Pine v4 signal and reversal rules on the January 2024 alternate Exness feed produced three BTCUSDT closes and one open short. The closed trades had 7,002.70 USDT gross P&L, a 26.69 USDT modeled fee, and 6,881.02 USDT net after funding. The sampled marked drawdown was 7.93%. The shorter publisher-clock replication using the same alternate feed had no closes. [Alternate-feed replay and source bounds](round156-energy/round156-3845-exness-binance-historical-replay.json)

## Pending strategies

| ID | Strategy | Latest evidence or missing input |
| --- | --- | --- |
| 10 | 1btc起Fmex空头解锁策略后市看空 | The issuer confirms an initial 1 BTC/day reward pool at the July 2020 reopening, and an exact September reward allocation change. The numerical March conversion fixing, BTCUSD_P order lifecycle, and matched FUSD debits and BTC credits remain missing. [Issuer notices](round159-fmex/round158-fmex-reopening-and-reward-clock.json) |
| 11 | 1btc起fmex多头解锁策略后市看多 | The issuer confirms the September 22 at 16:00 UTC transition from a 3:5:2 to a 7:2:1 trade/rank/rest allocation. The numerical March conversion fixing, BTCUSD_P order lifecycle, and matched FUSD/BTC credits remain missing. [Issuer notices](round159-fmex/round158-fmex-reopening-and-reward-clock.json) |
| 358 | FMEX简单交易挖矿机器人 | The original September 28, 2020 demonstration logs the live raw ticker frame and exchange timestamp to console. Its published source subscribes only to BTCUSD_P ticker, and the upstream and early fork inventories contain no persisted frames, inverse executions, admissions, or mining credits. |
| 359 | FMEX简单排序挖矿机器人 | The source-linked Step 3 and separate FMEX client subscribe only to BTCUSD_P ticker. The published trees and release inventories supply no sequenced depth, timed cover, or rank reward record. |
| 642 | OKEX期现对冲 | Common Crawl records verify three additional dated CoinMarketCap v2 Tether quotes. With each captured quote fixed, 30 paired BTC and ETH FMZ candle envelopes stayed below the 1.5% gate. The single-asset route, historical weekly contract identity and executable paired quotes remain missing. [Archive audit](round158-coinmarketcap/round158-642-static-cmc-archive-coverage.json) |
| 831 | RSI统计套利策略 | Wayback's June lookup for the first modeled order and follow-up returned no depth capture. The earliest decision is at 03:30:05 UTC, with a modeled 0.10909199 BTC order. The only native book is at 06:22:30 UTC, after the available trades. Timestamped depth, fallback and queue evidence remain missing. [Archive audit](round158-coinex/round157-831-exact-depth-archive-boundary.json) |
| 1201 | 三行代码实现阿尔戈斯机器学习快速解读行业新闻的反指策略 | Three archived QuantInfo Argus page bodies from October, December and January contain an empty predictions grid and a separate API request. No dated BTC score payload surfaced in 16 index ranges. The hourly BTC score series and first-publication times remain missing. [Archive boundaries](round159-argus/round159-1201-argus-static-common-crawl.json) |
| 4756 | 有人爆仓时开反向单 | FMZ's public revision record has no template reference. Both previously captured June 2021 control streams produce reverse flags under every tested whole-second startup phase when honoring newest-only reads. A zero wallet would still enter the missing position and cancel helpers before the sizing guard. No complete native liquidation replay was established. |
| 5141 | 简单的做市对冲功能 | A dated same-author Python archive has 16 empty adapter and worker operations and names no venue. Two runtime balance schemas remain possible. The original wallet and Huobi wrappers, dated inventory, and paired fills remain missing. [Source reproduction](round159-hedge/round159-5141-contemporaneous-market-maker-boundary.json) |
| 5661 | 震荡突破策略 | Digest-verified March HTML and April JavaScript bind the April 2020 UI to v1.4.10 and both Kitchen host names. The chart chunk name is known. Its bytes, original exact-time history response, external strategy settings, and fills remain missing. [Archive scope](round159-kitchen/round159-5661-april-ui-archive-boundary.json) |
| 6165 | Knock-in fixed coupon | The QCP proposal clock is 9:52:33 UTC on August 8, 2024. Coinbase spot stayed above 45,000 USD during the full term. QCP fixing terms, first coupon, actual fees and settlement remain unresolved. [Price and schedule boundaries](round158-qcp/round157-6165-qcp-conditional-boundary.json) |
| 6175 | Non-deliverable Bitcoin hashprice hedge | The January lifecycle gives $238.39 gross per 1 PH/s buyer, with unresolved fees and collateral. A later public contract-details example misses native gross by 584 satoshis and fails the first-day reconciliation. It supplies no attributable fee or settlement. [API example reconciliation](round159-luxor/round159-6175-luxor-api-example-reconciliation.json) |

## Priorities for continuing

1. **CoinEx #831.** Locate BTC/BCH book and order-state evidence around 27 June 2018 03:30:05–03:32:05 UTC, plus the historical candle convention. The June public trade capture yields earlier buy conditions, while its only book snapshot arrives at 06:22:30 UTC. [Timing evidence](round152-coinex/round152-831-earlier-entry-boundary.json) · [CoinEx exit-model evidence](round156-coinex/round156-831-strict-through-boundary.json)
2. **FMZ #4756.** Recover the original template binding and the six helper implementations before wiring liquidation data and fills into the host. The 2021 control contains events across all tested polling phases and reaches position and cancellation logic before the sizing guard. [Published revision and polling evidence](round152-liquidations/round152-4756-published-binding-and-tape-gates.json)
3. **Structured products #6165 and #6175.** Gather matched accepted terms, fixing, paid credit and fees. The QCP proposal has market sensitivity and no verified cash credits. The Luxor January settlement has a verified gross value and unresolved historical charges. The newer documentation example fails independent settlement arithmetic. [Luxor mark and cost boundary](round155-luxor/round155-6175-publisher-mark-boundary.json) · [January Luxor fee and margin boundary](round156-luxor/round156-6175-january-fee-margin-boundary.json) · [August Luxor collateral sensitivity](round157-luxor/round157-6175-collateral-and-fee-scope.json)
4. **Other legacy inputs.** FMEX #10/#11 need conversion and reward records, #358/#359 need inverse market events and attributable mining credits, #642 needs a time-stamped CoinMarketCap single-asset response, #1201 needs hourly Argus output and first-available timestamps, #5141 needs deployment and paired fills, and #5661 needs original KuMEX settings and Kitchen responses. Start with the references in the audit. [FMEX conversion controls](round153-fmex/round153-fmex-march-average-controls.json) · [KuMEX timing condition](round153-kumex/round153-5661-exclusive-to-conditional.json) · [Argus source boundary](round153-argus/round153-1201-argus-research-source-boundary.json)

A verified result requires the published strategy behavior, dated inputs, causal order sequence and fees, funding, exits or a verified no-order run where applicable. Preserve the original result rows during coverage edits and verify the pushed main ref. Keep credentials, private account responses and raw scratch files local.
