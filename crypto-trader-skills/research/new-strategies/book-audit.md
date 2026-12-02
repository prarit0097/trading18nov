# Round 4 book audit · time alignment, coverage and costs

The historical score reproduced exactly from all 23 sealed public input chunks, including the file hashes, decision counts and zero simulated fills. **Only 31 of 504 eligible symbol decisions had the complete one-minute history.** Every one of those 31 had enough current displayed contracts on both sides and a sufficiently narrow spread. The remaining exclusions came from missing signal conditions and insufficient projected movement after buying the ask or selling the bid. [Historical score](book-historical.json) · [Frozen rules](executable_book_rules.py)

## Date and evidence scope

The historical files are labeled 19 November by archive directory. Their actual received range was **19 November 2026 18:30:01 UTC to 20 November 08:34:59 UTC**, or **20 November 00:00:01–14:04:59 IST**. The 209-trade workbook day was **19 November IST**, and the earlier registered four-READY prospective period begins **20 November IST**. These book records are a historical feasibility sample overlapping the calendar of the earlier prospective study. The identities and interval recorded in the file manifest establish the input independently of the directory label. [Prior calendar and ledger](../workbook-analysis-2026-12-03.md)

The two finalized December chunks available for this audit spanned 2 December 19:28:14–19:34:59 UTC. The first is the original snapshot's public input with an identical SHA-256. The two-chunk aggregate digest is `914dbdf1c8311c9986463a9940f243ae78903f59b9b85b422aef2ef4249ae7f2`, defined as SHA-256 of the concatenated sorted individual lowercase hexadecimal hashes. The same digest for the 23 historical chunks is `7d25f3fe23a5d6afc2d9deb65593db02fbbc7d8efbcfa797f46ac9419e4c2994`. No open chunk or private account event entered either score. Subsequent forward files may expand the observation count. [Original forward snapshot](book-forward-snapshot.json)

## Clock and connection verification

For each candidate decision I independently reconstructed the last received book and mark at each sampled second using the raw event arrays. Each selected event's receipt was at or before the sample time. Both receipt age and exchange-event age were between zero and three seconds. Every returned merged price matched the selected raw fields and both inputs had the same connection identifier. Historical best bid was the first bid level and best ask was the stored ask record. The indexed book exchange clock uses the archived book-update timestamp. Separate metadata records the server publication time.

A controlled sequence separately exercised a future receipt, a future exchange timestamp on a received message, a receipt exactly at the sampling instant, a stale observation and an unequal book/mark stream. Each unavailable case was rejected. The as-of selector uses the latest retained received event, which can conservatively suppress a sample when its exchange clock is ahead. A same-stream requirement also spans all 61 sampled seconds and the execution path. A one-second sample can carry the same valid mark from a previous second. In the 31 complete historical windows the 61 rows represented 30–31 distinct mark updates and 60–61 distinct book updates. They are 61 time samples, not 61 independent price innovations. [Input adapter](book_inputs.py) · [Replay engine](book_replay.py)

## Signal attrition

| Stage | Historical sample | First two finalized December chunks |
| --- | ---: | ---: |
| Fifth-minute portfolio decisions | 168 | 1 |
| Funding-boundary decisions excluded | 42 | 0 |
| Eligible symbol decisions | 504 | 4 |
| Complete same-stream 61-second inputs | 31 | 1 |
| Passed current depth and spread veto | 31 | 1 |
| Mark-led direction before projected cost gate | 17 | 1 |
| Mark-led direction after projected cost gate | 0 | 0 |
| Two quote-refill cycles before testing costs | 0 | 0 |
| Depth breakout with imbalance and mark confirmation before testing costs | 1 | 0 |
| Depth breakout after projected cost gate | 0 | 0 |

The historical complete-window counts were BTC 14, ETH 0, SOL 5 and XRP 12. Historical ETH had 5,408 of its 13,228 input book updates rejected at receipt by the clock filter; that count does not alone explain all its missing windows. The sole complete December window was XRP. Historical current spreads ranged from 0.079 to 5.193 bp, median 2.413 bp. That December XRP spread was 5.315 bp. Both were inside the 8.9 bp cap.

For each mark-led trigger, compare its projected exit on the executable side of the mark to the actual entry side for each of the three required seconds. Take the weakest of those gross projected gains per trigger. Across the 17 historical candidate directions its median was **−3.386 bp** and its best was **+0.036 bp**. The single depth breakout projected **+6.608 bp** before the two-leg cost hurdle of approximately 17.8 bp. The one December mark-led trigger's weakest projection was **−4.431 bp**. Relaxing only the spread cap would leave these sampled decisions flat. Four simultaneous eligible signals, whole-basket performance and a live win rate are unmeasured in these samples.
