# Can catalogue rules 1482 and 4623 support a ten-minute Delta trade?

Both passed the earlier pooled screen for at least 30 closes per selection window, positive net under increased costs and zero unsettled positions. Their original fills used changing equity-based quantities. Six fixed-size transfer diagnostics below all lost after costs. These two existing public strategies therefore provide source hypotheses, with no verified edge for three-contract demo orders. [Workbook screen](../workbook-analysis-2026-12-03.md)

## What the source actually does

**1482 · Dynamic Envelope Moving Average.** The default anchor is the five-bar simple average of OHLC4. It places resting buys 5%, 10% and 15% below the anchor and sells at the corresponding distances above it. Each active rung uses one third of strategy equity divided by limit price. A moving limit at the anchor exits the position. The source declares 1,000 initial capital and allows pyramiding. Its FMZ comment specifies Binance BTC perpetual on a one-hour chart with a 15-minute base, 5 January to 4 February 2024. The catalogue simulation ran on 15-minute Delta trade candles. A five-minute wick at the old limit is insufficient evidence that our own order would fill. [Pinned source, lines 164–245](https://github.com/fmzquant/strategies/blob/7853bb2bf262c4567ac238d3552d97f0e50cb801/动态包络均线策略Dynamic-Envelope-Moving-Average-Strategy.md#L164-L245) · [Recorded replay](../delta-pinets-catalogue.json)

**4623 · Martingale Strategy with Expanded Moving Average Range.** The first entry buys when the close is more than 1% below the lower of the unequal 55- and 89-bar EMAs. The optional RSI and stochastic filters default to off. Initial units are equity divided by 32 times close. The next order adds the current position size at 2% below average entry. Further adds use 4% below average while open lots are below six. The profit limit is the average entry plus 3% divided by open-lot count. The source's strategy declaration is commented out; the catalogue used an implicit declaration. Its date helper always returns true, and a separate active instruction requests a market close on every bar after the default finish on 1 January 2020. That condition was true throughout the catalogue replay. The FMZ source comment specifies 2 October to 1 November 2023 on Binance BTC perpetual, one-hour chart and 15-minute base. The catalogue used a 15-minute Delta replay. [Pinned source, lines 164–225](https://github.com/fmzquant/strategies/blob/7853bb2bf262c4567ac238d3552d97f0e50cb801/拓宽均线区间的马丁格尔止损炒股策略Martingale-Strategy-with-Expanded-Moving-Average-Range-for-Stock-Trading.md#L164-L225) · [Compatibility record](../delta-pine-compatibility.json)

### Catalogue evidence

Reference spans 23 September–20 October 2026 IST inclusive. Later spans 21 October–3 November 2026 IST inclusive. Both periods contributed to member selection. A pooled row sums the two single-asset tests. Stressed net subtracts an extra 50% of recorded fees and execution cost. The numbers are USD on the catalogue's own exposure.

| Rule | Period | Net wins / closes | BTC net | ETH net | Pooled net | Pooled stressed net |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| 1482 | Reference | 77 / 109 | 600.68 | 220,115.92 | 220,716.60 | 219,149.72 |
| 1482 | Later | 20 / 36 | 28,643.63 | −11.11 | 28,632.52 | 28,466.38 |
| 4623 | Reference | 54 / 272 | −45.35 | 337.18 | 291.83 | 214.21 |
| 4623 | Later | 35 / 164 | 166.47 | −46.69 | 119.77 | 73.82 |

The dominant asset flips in both rules. For 1482 the unusually large dollar gain belongs to the simulated compounding and limit-fill model. For 4623 the pooled positive P&L coexists with less than 22% net wins in both periods. Both source files matched the catalogue's full-document SHA-256 hashes on download. 1482 begins `782b0ba41795c309` and 4623 begins `f14513a007a62891`.

## Fixed-size transfer diagnostics

An independent [read-only reproduction](catalogue_pair_check.py) checked the published workbook digest. Of 16,002 matching configurations, 6,399 had at least 30 closes in each period. Among those, 67 were net positive in both periods, 27 remained positive under higher costs and 11 of the 67 had zero unsettled exposure in both periods. Exactly the two pooled rows above met both the cost and settlement conditions. The after-cost realized-close drawdowns for #1482 were $2,679.11 and $55.10, in window order. The figures for #4623 were $152.80 and $64.12. Run `python -B catalogue_pair_check.py` to reproduce both identities, figures and screen counts.

Neither source defines a joint BTC/ETH/SOL/XRP entry, executable size for four simultaneous legs, or partial-basket cleanup. Independently pooling BTC and ETH supplies no evidence about those requirements. A position forced out ten minutes after entry can expire before the next completed original 15-minute bar. The envelope levels and EMA pullback can be computed causally from completed bars, but a fixed three-contract cap changes what happens afterward. For #1482 the cap replaces three equity-sized, independently resting levels. For #4623 a three-contract first fill leaves no capacity for the adverse-move doubling that controls its average entry and profit target. The diagnostics below retained only their entry ideas, and did not test four-coin simultaneity.

The following rules were specified before running these two adaptations. The August and November tapes had already been used in round 1. Thus they can diagnose transfer failure. Fresh confirmatory data would be needed for a favorable finding. The original September–October selection periods do not overlap these three diagnostic blocks.

- **1482 adaptation** uses the immediately preceding five completed five-minute OHLC4 values for its simple average. A just-completed positive-volume bar touching exactly one of the first ±5% limits signals a fade at the next traded bar's open. A simultaneous touch of both sides gives no signal. The backtest assigns no resting-order fill at the touch.
- **4623 adaptation** buys on the first positive-volume bar of a fresh move below 99% of the smaller unequal EMA. It detects a false-to-true transition in the eligibility condition. Seed each EMA with the first close after the start or a missing timestamp, update on every available contiguous candle, and allow transitions after 178 completed warm-up bars. Fix quantity; remove averaging and the original date-close condition.
- Both use the common three-contract, ten-minute simulator with hourly funding-boundary exclusions, 1% stop, 2% target, 5.9 bp fee and 3 bp drag each side. USD drawdown is on combined settled BTC and ETH trades. Replay reads the corresponding block's one-day warm-up and discards the entry when the next bar has no observed trade. Risk, portfolio chronology and daily limits use the shared runner. [Protocol](protocol.md) · [Delta input](delta-round1.json.gz) · [Runner at analysis, SHA-256 prefix 8976f136e0a2](replay.py)

| Adaptation | 2026 block (UTC) | Wins / settled | Gross USD | Net USD | Stressed net USD | Drawdown USD |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| 1482 | Aug 1–15 | 26 / 95 | −16.25 | −49.17 | −65.62 | 70.44 |
| 1482 | Aug 16–31 | 12 / 60 | −35.17 | −58.66 | −70.40 | 62.36 |
| 1482 | Nov 4–18 | 4 / 20 | −4.56 | −8.18 | −10.00 | 8.18 |
| 4623 | Aug 1–15 | 13 / 29 | −11.75 | −20.56 | −24.97 | 49.10 |
| 4623 | Aug 16–31 | 27 / 66 | +6.58 | −14.86 | −25.58 | 35.93 |
| 4623 | Nov 4–18 | 27 / 72 | +4.86 | −9.03 | −15.98 | 10.52 |

One additional 4623 August 16–31 entry lacked a trade price. Drawdown can span multiple days and exceed the daily stop. All six blocks had zero unresolved triggered exits. These rules entered quote-independent candle models; no account order was sent.

## Independent round 2 check

An independent calculation checked every recorded local-premium entry against lagged trade/mark closes, positive traded volume and hour-boundary eligibility. Four product unit sizes were applied directly to raw entry/exit prices to reconcile gross, fees, execution drag, net and win counts for all eight settled positions. May had 0/6 wins and −$7.86620915, June 0/1 and −$0.57630038, and July 1/1 and +$0.02102187. July also has one triggered position with unobservable exit. The reference is the public mark, and the simulated entry and exit use traded prices. [Round 2 evidence](round2.json)
