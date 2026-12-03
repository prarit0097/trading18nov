# Reading volatile fields last reduced waiting but yielded no four-coin snapshot

In eight authenticated India testnet snapshots on December 3, 2026, both schedules produced **zero fully fresh four-coin baskets out of four attempts each**. Reading product and leverage information first brought the book and mark reads closer to the decision time. In that schedule, half the books and more than half the marks already exceeded the three-second age limit when received.

| Measurement | Existing IOC reader (A) | Stable reads first (B) |
|---|---:|---:|
| Four-coin passes | 0/4 | 0/4 |
| Coin-level passes | 1/16 | 2/16 |
| Books stale when received | 4/16 | 8/16 |
| Books fresh at receipt but stale by decision | 1/16 | 0/16 |
| Marks stale when received | 10/16 | 9/16 |
| Marks fresh at receipt but stale by decision | 4/16 | 1/16 |
| Median time from book receipt to decision | 0.686 s | 0.053 s |
| Median time from ticker receipt to decision | 0.896 s | 0.238 s |
| Median duration of a whole snapshot | 1.260 s | 1.594 s |

The four adjacent pairs ran in AB, BA, BA, AB order from 06:08:31.914 through 06:09:32.836 UTC by the host clock. The difference in passing coins (B minus A) was +1, 0, 0 and 0. All 128 scheduled instrument reads completed, in addition to the initial authenticated-environment check. Both methods used actual exchange publication, host receipt and basket completion times. Neither produced a future-dated book or mark at receipt. Individual endpoints' staleness uses the unchanged host-clock policy and can include source update age, transport latency and host/exchange clock difference. A marginal coin pass at two distinct market times cannot isolate a scheduling effect.

This sample supports fetching the most time-sensitive observations close to the decision when measuring delays. It supplies no evidence that reordering makes the full basket executable under the existing gates. Market eligibility alone does not test a direction, margin, position risk, account limits or fill. The experiment used read-only calls and its process exited after the eighth snapshot.

Run `python -B r6_quote_schedule.py` and `python -B r6_quote_schedule_checks.py` to replay the preserved sample offline. The independent check rebuilt all quote timing classifications and the table from the public fields. The captured JSON has SHA-256 `667ab157bdbc09ebfa86f9352b6c987ce0b9924eda56585759aebeeb29bbb443`. [Registered comparison](r6_quote_schedule_protocol.md) · [Eight original snapshots](r6_quote_schedule_results.json)
