# Matched REST and WebSocket quote observations

At 17 of the first 18 scheduled decisions, both public quote sources could be compared at exactly the saved REST observer decision time. The REST route had zero four-book sets passing the three-second age, strict spread and two-sided three-contract depth checks. The native Delta WebSocket had two, at 20:55 and 21:10 UTC on December 2. The divergence rule returned no signal at either time. The remaining clock, 21:20 UTC, contained native receipts inside the same local millisecond as the decision, so ordering was unknown. All 18 scheduled clocks remain in the [evidence](book_transport_results.json).

| Paired eligible books, original 17 clocks | BTC | ETH | SOL | XRP | All four |
| --- | ---: | ---: | ---: | ---: | ---: |
| REST | 3 | 0 | 6 | 12 | 0 |
| Native WebSocket | 8 | 4 | 9 | 8 | 2 |

A clock mismatch limits this comparison. At 32 symbol observations, the native publication timestamp was 1.643–13.669 milliseconds later than the local receipt timestamp (median 9.191 milliseconds). Those observations failed the strict chronology check. Differences in timestamp precision and clock synchronization can contribute; these values do not identify network latency. Exchange-update age medians in the JSON are conditional on valid chronology and include their sample counts. Differences at 17 nearby clocks describe this session only.

On December 3 the 00:45 UTC slot offered one sealed, matched observation before diagnostic registration, with zero complete four-book sets for both sources. At the initial readout the 00:50 receipt was present but its native tape segment was still open. There were 16 future REST clocks. The protocol registers 00:55–02:10 UTC prospectively. The running native feed covers the first portion and a separately registered native collector starts at 01:31 UTC for the last eight clocks. Final outcomes require both finite streams to seal. [Registered comparison](book_transport_protocol.md) · [Collector timing](book_transport_extension.py)

Run `python -B book_transport_checks.py` for boundary, coverage, local ordering and depth tests. Run `python -B book_transport_audit.py` with the registered local source directories to rebuild the evidence after more segments are sealed. The audit verifies observer receipt hashes and native compressed/uncompressed hashes and sequences. Fresh public books provide no private fill or net P&L.

At the 01:00 UTC checkpoint the 00:45, 00:50 and 00:55 decisions had comparable records. Neither transport produced four eligible books at any of the three, and the frozen rule had zero signals. The 01:00 REST decision was present while native evidence for that clock was incomplete. Fourteen scheduled REST clocks remained. Of the three matched clocks only 00:55 followed the new transport registration.
