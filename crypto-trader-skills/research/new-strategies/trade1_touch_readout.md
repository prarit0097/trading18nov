# What could capping a demo buy at the last recorded ask have changed?

For 139 of the 209 verified three-contract purchases, the order journal saved the best ask checked before submission. The original submitted limit exceeded that ask 138 times and equaled it once. Across the 139 fills, 28 paid more than the earlier ask. The total price difference on those 28 buys was **$0.45750**. Replacing only those prices by the earlier ask, while keeping all original quantities, exits, fees and funding, would change the quoted cohort's net loss from $13.26409 to $12.80659. This tests an exact price substitution. The journal cannot establish what a different limit would have filled, at what price, or with which subsequent exits.

| Original fill against its own earlier ask | Legs | Actual winners | Gross USD | Actual fees USD | Signed funding USD | Actual net USD |
|---|---:|---:|---:|---:|---:|---:|
| At or below ask | 111 | 26 | +0.18150 | 11.82003 | -0.02369 | -11.66222 |
| Above ask | 28 | 10 | +1.30800 | 2.90987 | 0 | -1.60187 |
| Ask unavailable | 70 | 13 | -3.55350 | 7.07798 | -0.00562 | -10.63710 |

Of the compatible buys, 49 filled below and 62 at the earlier ask. Dropping the 28 incompatible fills entirely leaves the 111 compatible originals at -$11.66222. This is a retrospective subset; a changed order could have obtained another fill or left part of a four-leg basket exposed. SOL accounted for $0.18600 of the $0.45750 adverse difference, BTC $0.15750, ETH $0.09900, DOGE $0.00900 and XRP $0.00600. All 139 recorded quotes came from November 19 UTC. The campaign spans only one Indian trading day.

## What the four-coin timestamps establish

Of 31 exact BTC/ETH/SOL/XRP baskets, 20 contained four individual pre-submit quotes and 11 contained none. Eleven of the 20 had all buys at or below their respective earlier asks (3 winners, -$3.03669 net). Nine had at least one buy above ask (2 winners, -$4.44894 net). The actual dollar excess on the nine was $0.21150. **In none of the 20 were all four preflight checks complete by the first leg's submission.** None had all four checks completed by original basket creation. These counts describe sequencing of local checks. They do not establish the contemporaneous age of the book at each subsequent submission. The preflights recorded prices without displayed size. The original journal also contained 32 cancelled order records outside this verified-filled population; the 139 quoted fills cannot estimate a submission-to-fill rate.

The next measurable question is whether a four-coin basket can pass the original risk rules with a time-stamped, three-contract-deep ask on every market *before* the first order can be sent. A future shadow comparison can freeze those four quotes together, preserve the actual expiry of each quote, and follow the same proposed sides under ask-capped and original-limit rules. Each arm needs its missed opportunities, partial baskets, and time to complete measured separately. The present cohort shows a small dollar price difference and a large gap in simultaneous quote evidence. It supplies no positive net estimate for a new execution rule.

From this directory run `python -B trade1_touch_check.py` to validate the public partition sums, pinned registration, and cash accounting. Supply `--ledger-dir <original-ledger-directory> --workbook <original-trade1.xlsx>` for full local reconstruction. It checks recorded commissions and funding, original submitted caps, preflight times and fill prices against separate fill/workbook readers. The public report contains aggregate statistics. [Frozen audit](trade1_touch_protocol.md) · [Verified results](trade1_touch_results.json.gz)
