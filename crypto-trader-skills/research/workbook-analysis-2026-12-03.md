# Strategy and demo workbook analysis

**3 December 2026, IST** · Source checkpoint `e1a2999dc1a30204a5b62a83a0131ce8803fce4e`

## Main findings

- **The Delta demo campaign had negative expectancy on its recorded day.** All 209 trades closed, with 49 winners, 160 losers and −$23.90 net. Commissions explain most of the loss, and P&L also remained negative with commissions set to zero.
- **Longer modeled holds did not improve net P&L in the comparable sample.** On the same 75 entries, the 30-minute estimates produced more winners and a larger net loss than actual timed exits.
- **The historical catalogue can support a shortlist.** Its run rows span different instruments, venues, costs and fill models. Two-window screens narrow the candidates materially, and the comparable Delta directional tests yielded zero repeat after-cost winners.
- **The reviews produced a hypothesis for testing.** The frozen four-READY filter has mixed or losing retrospective evidence. The prospective comparison remains in collection.

## Source integrity and scope

| Workbook | Verified grain | What the counts mean |
| --- | --- | --- |
| `stratergies.xlsx` | 6,184 catalogue entries and 33,965 replay rows | 5,821 tested, 334 excluded, 17 existing reports and 12 pending. The original 785-entry cohort contains 469 tested, 304 excluded and 12 pending. |
| `trade1.xlsx` | 209 verified closed Delta India testnet orders | All 209 were three-contract longs. First fills and exits span 19 November 2026 IST. 65 baskets and one trading day constrain inference. |

The canonical historical workbook is the top-level `stratergies.xlsx` linked below. The nested `backtests/stratergies.xlsx` is an earlier snapshot. The canonical data have no duplicate full replay rows or duplicate comparable run descriptors. 33,455 rows directly identify 5,737 catalogue IDs. Of the 510 rows with blank IDs, 504 associate by group and rule name with 84 legacy tested catalogue entries, and six are the Always long benchmark. Reuse the legacy association with explicit group and rule checks.

Across the canonical replay table, 4,895 rows have no closes, 5,615 have 1–9, and 22,206 have a nonzero **Unsettled** count. A blank win rate means the closed-trade rate is undefined. Separate realized fields can include cash flows from unsettled exposure. 42 zero-close rows have nonzero values in the separate realized fields. Replay arithmetic reconciled for gross less fees and after-cost P&L including recorded funding. The workbook contains 172 market labels, with spot, linear and inverse derivatives and different quote currencies. Use individual BTC or ETH runs for per-market analysis and avoid counting pooled runs again. [Historical workbook](../outputs/01a1df70-6789-76b0-9431-f0c905a7987a/stratergies.xlsx) · [Campaign closeout](strategy-backtest-handoff.md)

## What happened in the Delta demo

| Measure | Observed value |
| --- | ---: |
| Gross trade P&L | −$2.06400000 |
| Commission | $21.80788456 |
| Signed funding | −$0.02931362 |
| Net trade P&L | −$23.90119818 |
| After-cost win rate | 49 / 209 = 23.44% |
| Net expectancy per closed trade | −$0.11436 |
| Mean winner / mean loser | +$0.13582 / −$0.19098 |
| Profit factor | 0.218 |
| Maximum cumulative closed-trade drawdown | $24.20854 |

Gross winners numbered 91. Fees and funding moved 42 of them below zero. Removing only the recorded commissions leaves −$2.09331. The observed average win and loss sizes imply a break-even win rate of 58.44% if those payoffs were held constant. This is an arithmetic threshold for the sample.

| Coin | Closed trades | Net winners | Commission | Net P&L |
| --- | ---: | ---: | ---: | ---: |
| BTC | 47 | 10 | $9.4657 | −$9.0078 |
| ETH | 61 | 16 | $3.4733 | −$2.7295 |
| SOL | 36 | 8 | $8.5878 | −$11.6178 |
| XRP | 60 | 15 | $0.1862 | −$0.2753 |
| DOGE | 5 | 0 | $0.0949 | −$0.2708 |

BTC and SOL accounted for 39.7% of trades and 82.8% of commission. Three contracts represented different notionals across coins, so these dollar totals describe the campaign's exposure mix. 14 of 65 entered baskets were net positive. Per-trade outcomes within a basket share market exposure. All exits were tagged as timed exits. Median first-fill-to-last-exit time was 604.42 seconds, the 95th percentile was 612.06 seconds, and the longest was 752.26 seconds. Drawdown here uses realized closes, without marking intratrade exposure. [Demo workbook](../outputs/01a1df70-6789-76b0-9431-f0c905a7987a/trade1.xlsx)

## Holding period and four-READY evidence

| Exit comparison | Matched orders | Actual timed net | Modeled longer net | Mean change per order |
| --- | ---: | ---: | ---: | ---: |
| 15-minute estimate | 131 | −$15.4386 | −$21.4670 | −$0.04602 |
| 30-minute estimate | 96 | −$14.1682 | −$18.5757 | −$0.04591 |
| 15-minute estimate on common cohort | 75 | −$12.0814 | −$14.7141 | −$0.03510 |
| 30-minute estimate on common cohort | 75 | −$12.0814 | −$14.7297 | −$0.03531 |

On the 75 common orders across 39 baskets, win counts were 15 actual, 13 modeled at 15 minutes and 20 modeled at 30 minutes. The missing estimates cover 78 orders at 15 minutes and 113 at 30 minutes. The estimates use workbook evidence status and paired order IDs. The 113 unavailable 30-minute cases include 71 funding ambiguities, 41 empty deadline trade minutes and one ambiguous boundary-minute bracket touch. These coverage gaps depend on time and market activity.

The recorded demo version selected feasible coins by turnover. The breakout label came from five-minute closed candles and was informational for the baseline entry rule. The Time Machine was outside that entry decision. There were 193 WAIT entries, 15 READY entries and one with an unavailable signal. WAIT netted −$18.77 and READY netted −$4.14. One executed basket contained four aligned READY fills. All four lost and the basket netted −$2.08012. Entry selection, asset mix and time make these observational subgroups unsuitable as a causal estimate of the filter. The 20 completed ten-trade reviews cover 200 distinct orders, with 19 losing groups and one net-positive group. Nine orders remain below the next review threshold. The recorded decisions were 19 retains and one candidate test, with no strategy promotion.

The October 21–November 3 pilot retained 860 of 3,360 windows, using a coverage filter that included deadline-bar activity. Four-READY had 36.84% wins across 76 modeled positions and −$0.1424 per fill at base costs. Its relative advantage in mean net P&L reversed under the higher cost setting. The separate September–October comparison had 21 usable dates, with 37 candidate fills. Four-READY had 16.22% wins and −$0.2381 per fill against baseline's 17.90% and −$0.1298. Both comparisons inform the design, while the registered 84-day window from 20 November 2026 to 12 February 2027, end exclusive, is the prospective test. The saved project state was collecting, with 23 complete decision snapshots, 20 deadline-book records and a 12-hour-20-minute capture gap. The registered comparison keeps the 10-minute exit. [Exit research and Reviews](../outputs/01a1df70-6789-76b0-9431-f0c905a7987a/trade1.xlsx) · [Initial pilot](../runs/trade1/research-ready-pilot.md) · [Separate 28-day comparison](delta-october-comparison.json) · [Prior campaign diagnosis](../../result1.md)

## Historical results that can be compared

### Delta fixed-hold cohort

Among the 13 directional rules on five-minute signals and ten-minute holds, the pooled BTC + ETH replay had three net-positive rules in Reference and one in Later. The BTC-only counts were zero and one. ETH-only counts were four and zero. **Zero repeated in both windows in the same market.** For example, pooled SMA20/50 went from +$486.28 on 212 closes to −$193.11 on 103.

The broader 510 legacy rows contain 255 matched scenario pairs, including the always-long baseline, 13 directional rules, relative-value rules, Jesse ports and TA-Lib patterns. 59 were gross positive in both windows. Zero were positive in both windows after recorded fees, and zero after all modeled costs. The windows were 23 September–20 October and 21 October–3 November 2026 IST. The original directional replay models entries from five-minute candles and uses nominal 5.9 bp commission and 3 bp execution drag per side. The demo has observed fills and a different entry rule and exposure mix. [Historical workbook, Delta backtests](../outputs/01a1df70-6789-76b0-9431-f0c905a7987a/stratergies.xlsx)

### Broad catalogue screen

Pair labels `Reference` with `Later`, and `Binance · Reference` with `Binance · Later`. Require identical catalogue ID, group, rule, market, exit rule, archive interval, order family, replay interval, Pine version and recorded repair. This produced 16,002 paired configurations. The small-sample and fee sensitivity below uses positive after-cost P&L in each window.

| Minimum closes per window | Eligible pairs | Positive pairs in both | Distinct IDs among positive pairs | Still positive with 50% extra recorded commissions and execution cost |
| ---: | ---: | ---: | ---: | ---: |
| 10 | 10,235 | 344 | 227 | 239 |
| 30 | 6,399 | 67 | 57 | 27 |
| 50 | 4,476 | 32 | 26 | 11 |
| 100 | 2,229 | 12 | 11 | 3 |

At 30 closes per window, the 27 stressed pairs span 24 IDs. The stress applies extra recorded fees and modeled execution drag to the same fills, with funding unchanged. It approximates cost sensitivity on the archived results. Only 11 of the 67 base-positive pairs have zero unsettled positions in both windows, and only two meet that condition and pass cost stress. The 134 positive-pair legs have blank funding and separate realized fields, and 96 legs have one or more unsettled positions. The screen uses the workbook's modeled net results on closed trades or lots. The windows have unequal lengths, and matching metadata can be blank on both legs. Overlapping assets and configurations share trades, and both windows were used for the screen. These are candidate counts for a later independent evaluation, with no pooled dollar ranking across quote currencies. [Historical workbook, Delta backtests](../outputs/01a1df70-6789-76b0-9431-f0c905a7987a/stratergies.xlsx)

### Separate Binance 30-minute sensitivity

Round 3's main workbook rows are on the 15-minute chart interval. Its separate 30-minute sensitivity in the companion report had 46 matched cases. Bear Power (#3506) was positive in both windows for BTC and ETH at 30 minutes. The BTC result had eight and four closes. The pooled 30-minute result was +34.70 and +61.33 USDT. At 15 minutes the pooled result was −37.79 and −107.90 USDT. Momentum MA Breakout (#1698) was positive in both ETH 30-minute windows and negative in both BTC windows. Its 20 later ETH closes were all winners, with one unsettled position. These outcomes show market and timeframe sensitivity. Compare using the workbook's **Replay interval** column. [Round 3 companion 30-minute results](fmz-round3-liquid-30m.json)

The workbook's distinct 338-rule Binance USD-M 30-minute study contains 2,028 rows. It had six pooled repeats, three BTC repeats and eight ETH repeats at base costs. The only rule positive in both windows for both single assets was #3874. It had 7 closes in each later asset run and 25.55% reference pooled realized drawdown. Its source order size was one full coin per entry, so its dollar P&L reflects a much larger position than the default fixed notional. In that study, the two pooled repeats with at least 20 closes per window were #1829 and #4885. Each was driven by one asset, and the weakest positive window had little additional fee headroom. A 30-minute chart interval in these studies describes signal/replay data frequency. The 30-minute exit estimates above measure time from a particular demo entry. [Larger 30-minute source study](delta-pine-liquid-replay.json)

## Verification record

The analysis ran in three passes. First we checked workbook provenance, unique keys and coverage. Then we recomputed the demo ledger, matched reviews by entry-order ID and reconciled historical fee and funding identities. Finally we repeated comparisons on identical entry IDs, repeated market configurations and cost and sample-size thresholds. Independent reviewers checked the demo ledger, historical workbook integrity, matched backtest cohorts, exit and READY evidence, and the broad screen.

Demo drawdown is the largest drop from peak cumulative net P&L including the zero starting point, with rows sorted by last UTC exit fill. Demo reported win rates are strictly positive net closes divided by verified closes. Individual history pairs retain source units, and the cost stress deducts half the sum of recorded fees and execution cost from each reported net value. Source workbook SHA-256 values are recorded below.

| Workbook | SHA-256 |
| --- | --- |
| `stratergies.xlsx` | `01e035a2dcba1a23ca2d25c987faa98eb0d708b68dc3ca419d332889f0cfe8be` |
| `trade1.xlsx` | `e929537728f08b5dfd7ada145cb994a7d42ed86cd642573d0cc6f4ac791c4bba` |
