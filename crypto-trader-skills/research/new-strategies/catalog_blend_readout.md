# Can two profitable catalogue signals choose a four-coin basket?

**On 25 fully priced standalone baskets, the combination won twice and lost $23.0032 after costs.** Another 18 admitted baskets had unknown exits. A fixed short-BTC/ETH, long-SOL/XRP basket lost $20.3302 across the same 25 priced clocks and beat the ensemble in each period. Both sequential accounts eventually suspended at unknown exits, so full account P&L and account win rates are unknown. The results do not support demo trading. [Protocol](catalog_blend_protocol.md) · [All decisions, costs and controls](catalog_blend_results.json.gz)

### Selection and source behavior

The existing workbook audit identified two comparable Binance 30-minute studies. Applying one rule to every strategy produced one repeat winner from each universe: each selected strategy had net-positive results in both periods separately on both BTC and ETH. The 46-candidate companion screen selected Bear Power (#3506), and the 338-candidate main screen selected Multi-Layer Volatility Band (#3874). In the later BTC window these had only four and seven closes, respectively. All eight selected source-market-window observations had an unsettled position. Both windows contributed to selection. Neither candidate had an established four-market Delta account edge. [Workbook audit](../workbook-analysis-2026-12-03.md) · [46-candidate source data](../fmz-round3-liquid-30m.json) · [338-candidate source data](../delta-pine-liquid-replay.json)

The transfer reconstructs Bear Power's actual OHLC branches, literal price-unit thresholds and persistent direction. It also reconstructs the band strategy's default true-range levels, individual layer triggers and rearming conditions. At each fixed clock those two source states vote separately on every coin. The two highest ranked coins are bought and the other two sold, with distance below the band basis resolving equal votes. The historical demo's 209 trades were all long and lost net on their recorded day; all-long is therefore a relevant comparison. The test also used opposite directions and a fixed split between majors and altcoins. Bear Power's raw levels of 1 and 10 favor different default states on a high-price contract like BTC and a low-price contract like XRP. The fixed split therefore tests whether the ensemble supplies anything beyond that price-unit effect. [Source-state reconstruction](catalog_blend.py)

### Results on Delta India testnet

| Primary trade-price signals | Nov 11–20 UTC | Nov 22–Dec 1 UTC |
|---|---:|---:|
| Scheduled clocks | 480 | 480 |
| Fully observed four-coin votes | 137 | 108 |
| Votes selecting long SOL/XRP and short BTC/ETH | 83 | 91 |
| Positive-volume planning minute missing | 79 | 88 |
| Entry-minute size below requirement or missing | 22 | 13 |
| Standalone priced / net winners | 20 / 1 | 5 / 1 |
| Standalone admitted with unknown exit | 16 | 2 |
| Gross USD | −2.2956 | +0.2430 |
| Fees / execution allowance USD | 11.2411 / 5.7158 | 2.6475 / 1.3462 |
| Net USD / 1.5× cost stress | −19.2525 / −27.7310 | −3.7506 / −5.7474 |
| Fixed-split net USD, same priced clocks | −18.4665 | −1.8636 |
| All-long net USD, same priced clocks | −23.7732 | +2.1683 |
| Sequential closes before unknown exit | 0 | 5 |

The forecasts matched the fixed split on 174 of 245 signals. Primary mark endpoints at all 245 signal clocks were positive only seven times after costs and totaled −$203.4157. Each dated block used its own $136.80 starting capital. A standalone basket uses the same starting balance solely to evaluate that opportunity. The separate chronological accounts update cash and the IST-day reserve from earlier settlements and stop further entries when an exit is missing. No candle was used to claim an actual account fill.

The preregistered alternative of computing the **source signals from mark bars** produced more complete source states. The first block had 408 signals, 69 priced standalone baskets, 13 net winners and −$54.3884 net. The second had 469 signals, 37 priced standalone baskets, six winners and −$49.8621 net. Another 68 admitted mark-signal baskets lacked complete exits. This makes **19/106 and −$104.2504** among the priced cases. Both variants used actual traded minute opens as execution proxies, requiring at least three contracts reported in the chosen entry and exit minute and never treating a mark as an execution. Actual queues and simultaneous bid/ask at these historical candle clocks remain unknown. [Full primary and reference results](catalog_blend_results.json.gz)

Four sealed December 2–3 native quote recordings covered eight eligible :05/:35 clocks through their deadlines. Four had a fresh, adequately sized four-coin entry book; four had a complete deadline book; two had both. None had a fully initialized direction from both sources on all four coins under either signal-input variant. The bid/ask-priced trade count is zero. [Native quote observations](catalog_blend_books.json)

**Verification.** The offline checker independently reconstructs both source states and their ranking, including data-gap resets, then recalculates controls, chronology, entry/exit sizes and costs. It passed 1,936 input-source/clock classifications (including native-book clocks) and 3,296 priced leg checks across account, standalone and control scenarios. Run `python -B catalog_blend_verify.py` beside the two compressed archives. The portable input archive SHA-256 is `36dea928e2dff382e745cf23ec905604d084af75133e9adaa6a8c0af859d2030`. [Portable public observations](catalog_blend_inputs.json.gz) · [Verifier](catalog_blend_verify.py)
