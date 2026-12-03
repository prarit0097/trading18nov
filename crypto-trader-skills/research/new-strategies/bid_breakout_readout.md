# Did a bid above the original breakout level identify profitable demo entries?

Of the 150 original leg submissions with a timely saved quote and signal, 15 had a best bid above their previously recorded 20-bar high before dispatch. Fourteen filled across seven baskets. All fourteen lost, including before commission in aggregate: gross −$2.33550000, commission $1.44174884, funding $0, net **−$3.77724884**. All 15 qualifying quotes came from the later half of a single trading day. The earlier half supplies no independent positive-signal observation.

| Original chronological group | Bid vs prior 20-bar high | Valid quotes | Filled | Net winners | Baskets with these fills | Gross USD | Commission USD | Funding USD | Net USD |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| First 46 attempts | Above | 0 | 0 | — | 0 | — | — | — | — |
| First 46 attempts | At or below | 18 | 16 | 7 | 6 | +1.63050000 | 1.94395803 | 0 | −0.31345803 |
| Last 47 attempts | Above | 15 | 14 | 0 | 7 | −2.33550000 | 1.44174884 | 0 | −3.77724884 |
| Last 47 attempts | At or below | 117 | 102 | 29 | 33 | +2.50950000 | 10.54934520 | −0.02369165 | −8.06353685 |

The bullish condition failed to identify a profitable fill in this sample. The 29 winners among 102 below-level fills in the same later group still added up to a loss. These groups can share baskets and differ in coin composition. They do not support reversing the signal or treating the seven above-level baskets as independent trading days. [Frozen comparison](bid_breakout_protocol.md) · [Aggregate source counts and sums](bid_breakout_results.json)

## What the original signal captured

The study joined 93 four-coin attempts and their 372 long intents to the original Trades sheet, which contains 209 verified fills. Each intent was for three contracts. The journal stores identical signal summaries in the plan and staged row. On 369 intents it retained the latest five-minute close time, closing price, preceding 20-bar high, relative volume, ready/waiting state and rule version. Three retained an unavailable reason. The original classifications were 31 ready, 338 waiting, three unavailable. In the implementation, ready requires a close strictly above the preceding high and positive mean volume across the preceding 20 bars; relative volume is recorded as the current volume divided by that mean. A ready reading does not impose a high-relative-volume hurdle. [Original signal calculation](../../crypto_skills/delta_signal.py) · [Breakout arithmetic](../../crypto_skills/trade.py)

The original execution journal retained 159 successful preflight bid/ask snapshots with local check time and venue timestamp. After the preregistered freshness and dispatch checks, 150 remained usable: 18/184 earlier and 132/188 later. Of these, nine original ready observations still had a bid above the level; two had fallen back to or below it. Six waiting observations had moved above and 133 remained at or below. The 222 other intents were excluded, including 210 without a saved successful quote among otherwise eligible records, eight stale at staging, three missing their signal and one failing the later time checks. These are first exclusion reasons; a staged intent can lack more than one field. A stored bid is a displayed price, with actual size, queue and a fresh synchronized basket still unproven.

**Whole-basket replay.** On 29 attempts (3 earlier and 26 later), all four legs had valid quotes before their individual dispatches. On **zero of 93** did the archive show all four qualifying quotes before the first dispatch. Later legs were checked sequentially. Applying a whole-basket selector using those later snapshots would use information the first order did not have. An additional future test of this hypothesis would need to save all four bid/ask levels, sizes and their observation times before sending the first order.

## Source and clock limits

The original signal summaries carry no raw candle-response checksum or actual candle-delivery timestamp. None of the 159 included preflight records carries the raw ticker response or its digest. In the separate four-ready archive, all 23 original candle-snapshot records were captured after the final staged basket. They cannot independently authenticate what the old scanner received before dispatch. Current hashes of the public calculation files establish reproducibility of the arithmetic, not the provenance or delivery time of each historical API response. No chart was redownloaded or substituted. Exchange and local timestamps are checked as recorded with the existing 15-second quote-age bound; historical inter-clock error is unmeasured.

An independent reconstruction from the staged plan signals, bids, dispatch times and workbook rows reproduced the selected counts, fills, net winners and net USD in every nonempty group. It separately reproduced the 3/26 fully observed sequential rosters and the zero simultaneous pre-dispatch rosters. The checker emits grouped data only and uses the original local account files read-only. [Source checker](bid_breakout.py)

