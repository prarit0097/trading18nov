# Strategy backtest handoff

The initial Codex session paused on **2 December 2026 at 10:00 p.m. IST (16:30 UTC)**. The owner later authorized Round 160 as a separate research pass.

## Campaign closeout

The owner closed this backtesting campaign after Round 160. The 469 tested entries and 304 documented exclusions are final for this campaign. The remaining 12 entries are preserved as pending with their evidence and missing inputs. Both Delta Demo entry holds were verified at closeout.

The verified workbook has 33,965 historical result rows in **Delta backtests**. A strategy can have multiple rows for different markets, windows or execution models. Workbook SHA-256 is `01e035a2dcba1a23ca2d25c987faa98eb0d708b68dc3ca419d332889f0cfe8be`.

For a later BTC/ETH shortlist, start with **Test coverage** to check eligibility and scope, then use **Catalogue ID** to match rows in **Delta backtests**. The 510 legacy baseline, directional, relative-value, Jesse and TA-Lib result rows with a blank ID retain their original group and rule names. Review them by those fields and market and window before linking them to a catalogue entry.

Keep market, quote currency, timing, sample size, costs and valuation basis attached to each result. The table includes after-cost P&L and drawdown alongside win rate. Use unseen periods to evaluate shortlisted configurations before using the results for strategy selection. The original report links below identify alternate feeds and model limitations.

## Checkpoint

The original backlog had 785 entries. The workbook marks **469 tested, 304 excluded with a recorded reason, and 12 pending (1.53%)** within that exact list. The excluded entries include standalone utilities, examples, and duplicates. Tested entries include documented alternate historical scopes and verified no-trade cases. The workbook covers 6,184 catalogue entries, including 5,821 tested and 351 excluded or represented by existing reports. Rounds 157 and 158 added verified results for four strategies. Round 157 added three Exness and Binance BTCUSDT historical simulations. Round 158 verified one completed Ribbon ETH autocall on Ethereum mainnet. The original FMZ and OKX executions for these alternate scopes remain unresolved.

- [Workbook](../outputs/01a1df70-6789-76b0-9431-f0c905a7987a/stratergies.xlsx)
- [Original 785-entry cohort](remaining-backtest-round6-coverage.json)
- [Round 160 audit and pending strategy IDs](remaining-backtest-round160-coverage.json)
- [Round 159 audit and pending strategy IDs](remaining-backtest-round159-coverage.json)
- [Round 158 audit and decision history](remaining-backtest-round158-coverage.json)
- [Round 157 audit and decision history](remaining-backtest-round157-coverage.json)
- [Round 156 audit and decision history](remaining-backtest-round156-coverage.json)
- [Round 155 audit](remaining-backtest-round155-coverage.json)

Both project Delta Demo entry holds were enabled during the research. The handoff and audit link each pending entry to its source boundaries. Further research can start from the verified GitHub main checkpoint.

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

Round 160 checked a distinct set of archives or data comparisons for all 12 IDs. Each case still has an unresolved material input. The workbook now records the latest verification for each of those entries.

| ID | Strategy | Latest evidence or missing input |
| --- | --- | --- |
| 10 | 1btc起Fmex空头解锁策略后市看空 | The 2019 mining referendum is now available from an exact first-party archive. Its FMEX-token proposal cannot establish the reboot-era BTC-for-FUSD cash flow. March conversion and original linked fills and credits remain missing. [Round 160 evidence](round160-fmex/round160-fmex-coinex-archive-coverage.json) |
| 11 | 1btc起fmex多头解锁策略后市看多 | The 2019 mining referendum is now available from an exact first-party archive. Its FMEX-token proposal cannot establish the reboot-era BTC-for-FUSD cash flow. March conversion and original linked fills and credits remain missing. [Round 160 evidence](round160-fmex/round160-fmex-coinex-archive-coverage.json) |
| 358 | FMEX简单交易挖矿机器人 | Archived first-party 2019 text establishes the proposed sources and lockup of token rewards and authenticates conditional VIP rates. No implementation result, dated attributable fills, mining credit or missing runtime helper was recovered. [Round 160 evidence](round160-fmex/round160-fmex-coinex-archive-coverage.json) |
| 359 | FMEX简单排序挖矿机器人 | Archived first-party 2019 text establishes the proposed sources and lockup of token rewards and authenticates conditional VIP rates. A sequence-contiguous book, actual snapshot clock, timed cover and attributable reward remain missing. [Round 160 evidence](round160-fmex/round160-fmex-coinex-archive-coverage.json) |
| 642 | OKEX期现对冲 | Original May 2019 package distributions preserve three 100-row CoinMarketCap test fixtures with dated Tether price_usd fields. Mock tests use the flat ticker-list bodies. The values predate the authored conversion change, and source-route HTTP capture, arrival and paired execution remain unavailable. [Round 160 evidence](round160-archives/round160-642-1201-5141-archive-coverage.json) |
| 831 | RSI统计套利策略 | A bounded public inspection of historical CoinEx developer repositories found no identified eligible quote-and-trade cassette. The contemporary primary market-status API returned HTTP 503 including its control pair, so no instrument availability inference follows. [Round 160 evidence](round160-fmex/round160-fmex-coinex-archive-coverage.json) |
| 1201 | 三行代码实现阿尔戈斯机器学习快速解读行业新闻的反指策略 | Three digest-verified 2020–21 FMZ pages preserve an identical hourly strategy and two image references. The June 6, 2020 capture establishes the published reference and formulas by that date. No attached hourly series or score publication timestamps are present. [Round 160 evidence](round160-archives/round160-642-1201-5141-archive-coverage.json) |
| 4756 | 有人爆仓时开反向单 | July and August 2021 Binance BTC and ETH liquidation archives produce different source decisions at every tested poll phase. Some simultaneous messages give opposite sides. USD-M and COIN-M are materially different signal inputs. The original template, balance-to-stream binding and closed ledger remain unresolved. [Round 160 evidence](round160-liquidation/round160-4756-paired-liquidation-polls.json) |
| 5141 | 简单的做市对冲功能 | Three digest-verified 2020–21 primary FMZ captures contain an identical Python block with both wildcard imports and no linked attachment. A reader-reported missing api exception is present by January 16, 2021. Original installed wrappers, inventory history and accepted hedges remain unavailable. [Round 160 evidence](round160-archives/round160-642-1201-5141-archive-coverage.json) |
| 5661 | 震荡突破策略 | Wayback returned seven empty availability responses for the v1.4.10 chart bundle path on legacy and successor host candidates. The digest-verified main bundle identifies the chart dependency. Exact historical history responses, authored settings and fills remain unresolved. [Round 160 evidence](round160-kumex/round160-5661-alternate-chart-hosts.json) |
| 6165 | Knock-in fixed coupon | Cega’s November 2022 issuer release gives a 27-day USDC rollover, a 50% downside barrier and a 15% performance fee on positive expiry profit. Its barrier depends on the worse-performing BTC or ETH underlying. This does not establish a BTC-only note with matching product mechanics, fixing, and cost. [Round 160 evidence](round160-issuer/issuer/round160-6165-6175-alternate-settlement-boundaries.json) [VETA single-BTC follow-up](round160-issuer/veta/round160-6165-veta-fcn-boundary.json) |
| 6175 | Non-deliverable Bitcoin hashprice hedge | The filed Bitnomial HUP exchange fee holiday and published final settlements give part of a credible alternate test. The clearing report shows one November 2024 traded lot, but the monthly report and public market data leave its contract, date and entry price unidentified. Any applicable clearing and brokerage costs are still unverified. [Round 160 evidence](round160-issuer/issuer/round160-6165-6175-alternate-settlement-boundaries.json) |

## Priorities for continuing

1. **CoinEx #831.** Locate BTC/BCH book and order-state evidence around 27 June 2018 03:30:05–03:32:05 UTC, plus the historical candle convention. The June public trade capture yields earlier buy conditions, while its only book snapshot arrives at 06:22:30 UTC. [Timing evidence](round152-coinex/round152-831-earlier-entry-boundary.json) · [CoinEx exit-model evidence](round156-coinex/round156-831-strict-through-boundary.json)
2. **FMZ #4756.** Recover the original template binding and the six helper implementations before wiring liquidation data and fills into the host. The 2021 control contains events across all tested polling phases and reaches position and cancellation logic before the sizing guard. [Published revision and polling evidence](round152-liquidations/round152-4756-published-binding-and-tape-gates.json)
3. **Structured products #6165 and #6175.** Gather matched accepted terms, fixing, paid credit and fees. The QCP proposal has market sensitivity and no verified cash credits. VETA documents a single-BTC product whose example uses the same level for the conversion trigger and strike. On-chain logs exist. An issuer ABI and matched terms are needed to establish any executed product with separate protection and strike. The Luxor January settlement has a verified gross value and unresolved historical charges. The newer documentation example fails independent settlement arithmetic. [Luxor mark and cost boundary](round155-luxor/round155-6175-publisher-mark-boundary.json) · [January Luxor fee and margin boundary](round156-luxor/round156-6175-january-fee-margin-boundary.json) · [August Luxor collateral sensitivity](round157-luxor/round157-6175-collateral-and-fee-scope.json)
4. **Other legacy inputs.** FMEX #10/#11 need conversion and reward records, #358/#359 need inverse market events and attributable mining credits, #642 needs a time-stamped CoinMarketCap single-asset response, #1201 needs hourly Argus output and first-available timestamps, #5141 needs deployment and paired fills, and #5661 needs original KuMEX settings and Kitchen responses. Start with the references in the audit. [FMEX conversion controls](round153-fmex/round153-fmex-march-average-controls.json) · [KuMEX timing condition](round153-kumex/round153-5661-exclusive-to-conditional.json) · [Argus source boundary](round153-argus/round153-1201-argus-research-source-boundary.json)

A verified result requires the published strategy behavior, dated inputs, causal order sequence and fees, funding, exits or a verified no-order run where applicable. Preserve the original result rows during coverage edits and verify the pushed main ref. Keep credentials, private account responses and raw scratch files local.
