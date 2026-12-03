# Two prospective depth-rank decisions on December 3

Neither registered decision produced a four-coin direction. The test required three consecutive one-second samples with four eligible books before ranking the coins. At each decision its first sample failed. No basket reached entry, funding, margin or exit evaluation. The probability of a profitable close and after-cost P&L remain unknown. No orders or fills occurred. [Protocol](microrep_protocol.md) · [Terminal evidence](microrep_final.json)

| Decision UTC | First required sample UTC | Observed reason |
|---|---|---|
| 01:01:00 | 01:00:58 | ETH and XRP publications were stamped 6.669 ms after the local decision sample. Both messages had been received 31 ms before the sample. |
| 01:11:01 | 01:10:59 | The BTC book's exchange update was 3,318.360 ms old, beyond the 3,000 ms allowance. The receipt was 77 ms old and the publication was 37.356 ms old. |

The public recorder reached its planned duration and sealed 125,658 rows across 11 chunks. An independent pass verified the compressed and expanded hashes and the full sequence, then recovered the most recent book for each coin at both veto times. Because neither basket had an admissible direction, the two planned ten-minute holding periods supplied zero measurable returns. [Replay](microrep_replay.py) · [Independent reconciliation](public_window2_verify.py)
