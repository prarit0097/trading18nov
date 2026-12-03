# Did the demo strategy make money again after a winning basket?

After a verified win, the next basket won 5 of 14 times (35.7%) and lost $3.87 in total. Gross P&L was already -$0.02700 before $3.84262407 in commission. Average net per basket was -$0.27640. After a non-winning basket the win rate was 9/50 (18.0%) and average net per basket was -$0.37460. These counts cover all 64 transitions between 65 actual demo baskets.

| Previous basket when the next decision was made | Baskets | Winning baskets | Gross USD | Fees paid USD | Signed funding USD | Net USD |
|---|---:|---:|---:|---:|---:|---:|
| Winning | 14 | 5 | -0.02700 | 3.84262407 | 0 | -3.86962407 |
| Non-winning | 50 | 9 | -1.23450 | 17.46614566 | -0.02931362 | -18.72995928 |
| First basket, no predecessor | 1 | 0 | -0.80250 | 0.49911483 | 0 | -1.30161483 |
| All baskets | 65 | 14 | -2.06400 | 21.80788456 | -0.02931362 | -23.90119818 |

For the exact BTC/ETH/SOL/XRP basket, the ordering reversed. After a win, 1/6 won (16.7%, -$3.77148 net); after a non-win, 6/24 won (25%, -$10.38361 net). The one remaining exact-four basket came first. Group sizes, coin composition and a single market day limit inference. After-win outcomes lost $2.36421 across the first six decisions in that group before UTC midnight and $1.50542 across its eight decisions after UTC midnight. Both calendar segments fall on November 19, 2026 in India.

## What was known before the next decision

The reconstruction reconciles 209 long legs of three contracts each, their 418 exchange fills and the fee-inclusive ledger against the workbook. It binds the 418 commission rows to fills; 208 gross P&L cashflows to symbol, entry, exit, quantity and signed amount; and six funding rows to distinct symbol and amount pairs. Identical cashflow keys occurred once. Of the possible one-to-one assignments, only one assigned every posting to a closing fill that preceded or equalled that posting. This used the recorded exchange clocks; the maximum source time for each basket was the latest exit fill or associated cash posting. In all 64 comparisons that time was strictly before the next decision. Actual local notification, reconciliation and display times are unavailable.

The comparison keeps every original basket as a reference outcome, including those an after-win rule would have skipped. Operating such a rule would require continuing to observe credible outcomes for skipped opportunities. All returns here came from original testnet fills. The pooled hit-rate difference did not produce a profitable group or repeat on a second independent Indian trading day.

## Reproduction

Run `python -B ledger_win_follow_check.py` to cross-check the public aggregate arithmetic and dates. For the owner-side reconstruction, add `--ledger-dir <original-ledger-directory> --workbook <original-trade1.xlsx>`. The checker reads these inputs locally, verifies the workbook fingerprint, reconciles fills and cash postings, and compares the resulting groups with the public [aggregate results](ledger_win_follow_results.json). The public record contains group totals and a workbook fingerprint. [Frozen diagnostic](ledger_win_follow_protocol.md)
