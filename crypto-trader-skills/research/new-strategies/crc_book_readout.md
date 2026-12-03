# An independent order book added one usable four-coin second

At 17:34–17:36:59 UTC on December 3 the existing last-change freshness test saw four or more sufficiently deep books in **59 of 180 seconds**. Switching to publication time alone would have indicated 106 seconds. Requiring independent same-venue evidence of an unchanged quote added only **one second**, at 17:35:03 UTC. Keeping the existing evidence and admitting the one corroborated exception gives 60/180. Requiring both channels everywhere would give 54/180. The archived strategy trials retain their registered gates. These observations assess available quotes. They do not price a basket, verify protective orders or measure win probability.

| Data requirement | Seconds with at least four qualifying symbols out of five |
|---|---:|
| L1 publication within 3s, chronology, tick and depth checks | 106 |
| Same and last change within 3s | 59 |
| Contiguous, CRC-valid depth with venue timestamp within 3s | 63 |
| Current publication corroborated on both prices and both sizes by that depth | 54 |
| Earlier last-change rule plus corroborated exceptions per coin | 60 |

Only BTC had a second with a certainly fresh re-publication, a confirmed bid/ask and size, and a last change older than the original threshold. The remaining four coins each had zero such seconds. Conditional on this observation period, reclassifying timestamps alone would greatly overstate the evidenced gain in quote coverage. Price and protection checks could still reject the one extra second. Future replication can reuse the original test without admitting an order.

The finite public testnet capture contained 24,431 host-timestamped records and 1,525 checksum-verified snapshot/update states from initialization through the terminal receipt. There were zero recorded CRC mismatches or sequence gaps on this connection. Python reproduced all 180 seconds from the portable wire archive. An independent Node reconstruction matched the selected packet sequences and verdicts for all 900 coin-seconds. Replay tests also covered absent initial snapshots, changed checksums, a dropped sequence and recovery from a fresh snapshot. Both NTP providers returned usable receipts. [Frozen design and official channel documentation](crc_book_protocol.md) · [Raw public feed](crc_book_original.jsonl.gz) · [Timed results](crc_book_results.json.gz) · [Independent reconstruction](crc_book_checks.mjs)
