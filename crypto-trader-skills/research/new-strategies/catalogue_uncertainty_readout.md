# How much evidence do the catalogue winners carry?

**Treat the historical winners as candidate generators. The source evidence does not distinguish their apparent edge from selection on the same market paths.** A narrower comparison contains 384 distinct 30-minute Pine sources, four BTC/ETH market-period rows per source and two pooled rows per source. All 384 saw the same 28-day reference and immediately following 14-day later period. The 768 pooled rows repeat the sums of their components. They contribute zero extra replications. [Source audit and verified dates](catalogue_uncertainty_results.json)

| Evidence from the comparable 30-minute cohort | Count |
|---|---:|
| Distinct sources / direct market-period rows | 384 / 1,536 |
| Sources with at least one close in each of four cells | 379 |
| Sources with at least 30 closes in each cell | 249 |
| Sources with a close in every cell and no unresolved lots | 79 |
| Both markets positive after costs in the reference window | 3 |
| Both markets positive after costs in the later window | 10 |
| Positive in all four cells | 2, IDs 3506 and 3874 |
| Positive in all four cells with no unresolved lots | 0 |

The dates were September 23–October 20 and October 21–November 3, 2026, in India time. BTC and ETH each had 1,344 reference and 672 later half-hour bars. Zero additional elapsed dates are created by testing more strategies or both coins. There are **42 observed calendar days**, not 42 established independent draws. The summary files contain no date-level trade outcomes to identify effective independent sample size, day-block variance, or a position-level significance test.

**What the apparent repeat measures.** Two of three source rules with both markets positive in the reference window also had both positive later. Researchers saw both windows before highlighting those two. Given only the two observed marginal counts (3 and 10 out of 384), their overlap can range from 0 to 3; the observed overlap is 2. Independently shuffling source labels between windows would yield an average overlap of 5/64, but strategies share exposures, data and sizing conventions. That relabeling is not a defensible chance model for profitability. No historical p-value or prospective win probability follows from those counts.

### What can be recovered for selected sources

| Source | Reference wins / closed, open | Later wins / closed, open | What can change interpretation |
|---|---|---|---|
| 1829 | 132/339, 0 | 76/163, 0 | Pooled gains of 109.41 and 56.66 USDT coexist with BTC losses in both periods. ETH supplied the pooled gain. |
| 3506 | 17/53, 2 | 11/30, 2 | If both outstanding lots each close once, later all-lot hit rate is bounded by **11/32 to 13/32** (34.4%–40.6%). |
| 3874 | 20/32, 2 | 13/14, 2 | The highlighted 92.9% later closed hit rate becomes **13/16 to 15/16** (81.3%–93.8%) when allowing both outstanding outcomes. There were only seven closes per coin in that later period. |
| 4885 | 30/50, 0 | 16/26, 1 | Reference pooled net was only 1.48 USDT; ETH lost in the same reference period. Later all-lot range is 16/27 to 17/27. |

The outstanding-lot intervals are exact conditional arithmetic: each unresolved lot must eventually produce one binary after-cost outcome. They are not confidence intervals and place no monetary bound on the final P&L. Aggregate profit and observed win rate also measure different outcomes. Source-specific sizing prevents comparing raw dollar returns as equal-risk four-coin returns. [Pooled and per-coin counts](catalogue_uncertainty_results.json)

### How to use the original workbook

Across the broader workbook, **16,002** reference/later configuration pairs were available, **6,399** had at least 30 closes in both, **67** had positive base net in both, **27** also stayed positive with 1.5× costs, and only **2** of those 27 had no unsettled lots. Both survivors, IDs 1482 and 4623, were **pooled BTC+ETH Delta rows**. They belong to a different screen from the Binance 30-minute sources above. The 16,002 include different engines, markets, exit rules and sampling, so they are not 16,002 independent hypotheses. [Original workbook cross-check](catalogue_uncertainty_workbook.json)

For the next decision, count old dates as discovery and **zero future confirmations** for strategies chosen using both old windows. Freeze the proposed rule, controls, sizing, cost model and a complete later date block before exposing its outcomes. Compare all policies on that block at the same timestamps, retain unresolved outcomes, and keep a single combined return per portfolio and date. If many claims will be tested on the same new dates, specify the family and uncertainty method beforehand; counting each coin, pooled row or trade as an independent trial overstates precision. This approach discounts the whole selection process without inventing a numerical haircut on wins or returns.

Run `python -B catalogue_uncertainty.py` for the two exact source-archive checks. Run `python -B catalogue_uncertainty.py --workbook` with openpyxl and the original workbook present to repeat the broader, hash-pinned screen. [Verification code](catalogue_uncertainty.py)
