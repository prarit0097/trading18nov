# Matched REST and WebSocket quote observations

**The December 3 replication finished with all 18 decision times matched.** Neither transport supplied an eligible four-book set at any clock. The first two matched times preceded registration of the transport comparison. The 16 prospective times also had zero complete sets. The native tape supplied all 72 per-symbol observations, and every publication timestamp fell after its local receipt timestamp by 40.769–88.697 ms (median 60.699 ms). These crossed clocks fail the registered chronology check; the difference cannot establish actual network latency. The one divergence signal at 01:40 UTC therefore had no usable four-book set from either transport under the registered checks. [All matched receipts](book_transport_results.json) · [Public signal result](resumed_forward_readout.md)

| Eligible symbol quotes, December 3 | BTC | ETH | SOL | XRP | Complete four-coin sets |
|---|---:|---:|---:|---:|---:|
| REST, all 18 clocks | 5 | 5 | 8 | 7 | 0 |
| Native WebSocket, all 18 clocks | 0 | 0 | 0 | 0 | 0 |

Both native recorders reached their time limits. An independent raw pass verified the original capture's 125,658 records in 11 chunks and the extension's 103,383 in nine chunks. It reproduced every selected native publication-minus-receipt difference and matched each REST snapshot against its scheduled receipt. Zero comparable complete sets in this replication leaves the P&L effect of switching transports unknown. [Independent reconciliation](public_window2_verify.py)

At 17 of the first 18 scheduled decisions, both public quote sources could be compared at exactly the saved REST observer decision time. The REST route had zero four-book sets passing the three-second age, strict spread and two-sided three-contract depth checks. The native Delta WebSocket had two, at 20:55 and 21:10 UTC on December 2. The divergence rule returned no signal at either time. The remaining clock, 21:20 UTC, contained native receipts inside the same local millisecond as the decision, so ordering was unknown. All 18 scheduled clocks remain in the [evidence](book_transport_results.json).

| Paired eligible books, original 17 clocks | BTC | ETH | SOL | XRP | All four |
| --- | ---: | ---: | ---: | ---: | ---: |
| REST | 3 | 0 | 6 | 12 | 0 |
| Native WebSocket | 8 | 4 | 9 | 8 | 2 |

A clock mismatch limits this comparison. At 32 symbol observations, the native publication timestamp was 1.643–13.669 milliseconds later than the local receipt timestamp (median 9.191 milliseconds). Those observations failed the strict chronology check. Differences in timestamp precision and clock synchronization can contribute; these values do not identify network latency. Exchange-update age medians in the JSON are conditional on valid chronology and include their sample counts. Differences at 17 nearby clocks describe this session only.

On December 3 the 00:45 UTC slot offered one sealed, matched observation before diagnostic registration, with zero complete four-book sets for both sources. At the initial readout the 00:50 receipt was present but its native tape segment was still open. There were 16 future REST clocks. The protocol registers 00:55–02:10 UTC prospectively. The running native feed covers the first portion and a separately registered native collector starts at 01:31 UTC for the last eight clocks. Final outcomes require both finite streams to seal. [Registered comparison](book_transport_protocol.md) · [Collector timing](book_transport_extension.py)

Run `python -B book_transport_checks.py` for boundary, coverage, local ordering and depth tests. Run `python -B book_transport_audit.py` with the registered local source directories to rebuild the evidence after more segments are sealed. The audit verifies observer receipt hashes and native compressed/uncompressed hashes and sequences. Fresh public books provide no private fill or net P&L.

At the 01:00 UTC checkpoint the 00:45, 00:50 and 00:55 decisions had comparable records. Neither transport produced four eligible books at any of the three, and the frozen rule had zero signals. The 01:00 REST decision was present while native evidence for that clock was incomplete. Fourteen scheduled REST clocks remained. Of the three matched clocks only 00:55 followed the new transport registration.
