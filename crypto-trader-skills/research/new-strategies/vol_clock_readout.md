# Native mark callback timing on December 3, 2026

The 06:35 UTC supplementary clock established publication-before-callback ordering for **591 of 1,217** native market marks. The original entry-only clock established 120 on the identical mark set. All 120 retained their status, and 471 additional packets gained support. The remaining 626 packets fell outside the verified prefix after the clock worker stopped. No trade qualified at 06:35 because XRP's source candle volume was below the existing minimum. These counts measure conditional time ordering, independently of fills, costs and the other strategy gates.

| 06:35 fixed-window mark stream | Received | Original ordered | Prior-minute ordered | Prior-minute unknown |
|---|---:|---:|---:|---:|
| BTC | 305 | 30 | 148 | 157 |
| ETH | 304 | 30 | 148 | 156 |
| SOL | 304 | 30 | 147 | 157 |
| XRP | 304 | 30 | 148 | 156 |

Google and Microsoft's measurements passed the two-provider checks in six rounds at 06:35:15, 06:36:15, 06:37:15, 06:38:15, 06:39:15 and 06:40:15 UTC (scheduled). The last committed heartbeat was 06:40:26.026577700 host UTC. The local worker recorded an error at 06:40:26.833979600. A complete temporary file was present beside the older committed checkpoint, and a reader had opened the checkpoint in the same second. That evidence is consistent with a Windows file-replacement collision. The exception text was unavailable, so the cause is unverified. The final five scheduled rounds are explicitly missing. The recovered public file records both available hashes and uses the last committed heartbeat as its hard coverage limit.

The original two-slot worker was already terminal before 07:05. The original 07:05 cohort therefore has 11 missing rounds. The prospective 07:05 replacement has its own registration, worker, evidence and output. Its first round is scheduled at 07:05:15 UTC. It writes each record to a separate immutable filename with a private single-use lease. To stop at the usage reserve, verify the current PID/program against the replacement lease and run `python -B vol_clock_replacement.py stop <verified-pid>`. After terminal status, run `python -B vol_clock_replacement.py seal` followed by `python -B vol_clock_coverage.py 1796281500 --replacement --publish` when the original native mark archive is ready. A separate test verified that on the scratch volume an open reader of a prior record cannot block publication to new filenames.

Replay the 06:35 evidence with `python -B vol_clock_coverage.py 1796279700`; reproduction uses the portable public probes and unchanged native market archives. Causal conclusions assume both providers, exchange time, host wall clock and bounded drift describe the same timeline. Callback times have millisecond precision. Neither observing publication order nor observing a printed price proves an executable fill.
