# DOGE made two development baskets affordable. Both lost after costs.

**Do not advance the roster rule.** Giving the unchanged four-coin spot signal a fifth possible futures contract allowed two additional fully priced production simulations on the already studied September/October opportunities. Both substituted DOGE for SOL and both lost after costs. Across the two later November-based blocks the dynamic production planner selected the same original BTC/ETH/SOL/XRP roster at every signal. Its nine simulations in the original signal directions won twice and lost **$7.29778** in total. No native demo basket reached a verified model exit on any of the twelve signals. [Registered design](jump_roster_protocol.md) · [Per-opportunity decisions and outcomes](jump_roster_results.json.gz)

| UTC period | Original signals / scheduled clocks | Production candidate wins / settled | Gross USD | Fees | Execution allowance | Net | Stress net | Matched always-long net | Matched reverse net | Fixed original four settled |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| September 14–20 development | 2/168 | 0/1 | +0.50850 | 0.38548 | 0.19600 | −0.07298 | −0.36372 | −0.07298 | −2.31027 | 0 |
| October 12–18 development | 1/168 | 0/1 | +0.22230 | 0.41543 | 0.21123 | −0.40436 | −0.71769 | −0.40436 | −0.84896 | 0 |
| November 11–20 evaluation | 5/240 | 1/5 | +0.09000 | 2.87660 | 1.46268 | −4.24928 | −6.41892 | +0.12772 | −4.42928 | 5 |
| November 22–December 1 evaluation | 4/240 | 1/4 | +0.12330 | 2.10265 | 1.06915 | −3.04850 | −4.63440 | −6.42410 | −3.29510 | 4 |

The development production settlements both took BTC, ETH, XRP and DOGE long. The other September opportunity failed the margin budget with the products available at that clock. For the two later production periods the original four, dynamic five, reverse and always-long arms were all scored on their own planned directions and on the same available clocks. The dynamic roster changed none of the nine outcomes versus the original roster. Independent standalone candidate totals and running-account net totals agreed in each period. November production running drawdowns were $4.24928 and $3.57426 respectively. Across the four demo periods there was zero admitted exposure, so those modeled running accounts stayed flat and the standalone demo basket win rate is undefined. All six policy/roster combinations and their paired comparisons are preserved.

### Why the demo simulation could not settle a basket

Of twelve native demo signals, the pre-entry planner had fewer than four eligible coins ten times. It found a four-coin plan twice. The September 14 plan substituted DOGE for SOL, but the selected XRP opening minute reported zero volume. The November 30 plan took BTC, ETH, SOL and DOGE, but DOGE's opening minute reported zero. No coin was substituted after these vetoes. The following coverage uses all twelve signal clocks per market. A missing published candle is not evidence of zero trading. Missing and incomplete columns can overlap.

| Venue and coin | Eligible before selection / 12 | Incomplete set of 24 preceding five-minute bars | Missing preceding trade minute | Returned preceding minute with zero contracts | Included in selected roster |
|---|---:|---:|---:|---:|---:|
| Demo BTC | 12 | 0 | 0 | 0 | 2 |
| Demo ETH | 10 | 1 | 2 | 0 | 2 |
| Demo SOL | 5 | 1 | 7 | 0 | 1 |
| Demo XRP | 6 | 3 | 5 | 0 | 1 |
| Demo DOGE | 2 | 7 | 10 | 0 | 2 |
| Production BTC | 12 | 0 | 0 | 0 | 11 |
| Production ETH | 12 | 0 | 0 | 0 | 11 |
| Production SOL | 12 | 0 | 0 | 0 | 9 |
| Production XRP | 12 | 0 | 0 | 0 | 11 |
| Production DOGE | 7 | 1 | 4 | 0 | 2 |

Twelve clocks used four spot anchors and five possible execution products. BTC, ETH, SOL, XRP and DOGE represent, respectively, 0.003 BTC, 0.03 ETH, 3 SOL, 3 XRP and 300 DOGE per three contracts. All ten public product snapshots showed live, operational contracts on retrieval. Their historical specifications and listing states on every simulated date are not archived in these snapshots. The modeled planner uses preceding minute closes with a 3 bp half-spread for price planning, selects by trailing two-hour USD turnover, and checks signed risk on the padded price and at entry. Measured OHLCV and next-minute exits cannot verify simultaneous execution or an account fill.

The study has 816 preassigned clocks, 12 unchanged jump-recovery signals, 88 newly checksummed spot archives across the two later periods, and 380 public Delta responses, including ten product snapshots. Every Delta receipt retains the URL, raw response checksum, retrieval time and returned-row coverage. The later blocks had only five and four signal clocks, so neither could satisfy the registered ten-priceable-baskets-per-block requirement even with perfect market coverage. [Source and clock registry](jump_roster_signals.json.gz) · [Public market data and receipts](jump_roster_delta.json.gz) · [Replay](jump_roster.py)
