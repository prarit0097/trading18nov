# Fresh BTC and ETH dollar quotes were available on both exchanges

On December 3, 2026 we observed fresh BTC/USD and ETH/USD quotes from Coinbase and Kraken at **all 300 registered one-second decisions**, from 20:52:00 through 20:56:59 UTC. The strategy's ten-second direction was measurable at 296 decisions. Zero qualified. The largest conservative same-direction move shared by BTC and ETH on Coinbase was **16.40 basis points**, below the registered 26.7 basis point hurdle. The first four decisions lacked an earlier clock calibration for their ten-second comparison. [Registration](direct_bbo_protocol.md)

| Price or size check | Decisions with both requested quantities | Best spread shared by both coins | Above 26.7 bp |
|---|---:|---:|---:|
| Buy Kraken ask and sell Coinbase bid | 50 / 300 | −2.7893 bp | 0 |
| Buy Coinbase ask and sell Kraken bid | 53 / 300 | +0.7443 bp | 0 |

These are quoted cross-venue spreads before fees and transfer costs, requiring 0.003 BTC and 0.03 ETH on both sides for every quote that could have been latest. A failed size check means the clock bounds could not guarantee the requested depth on both coins. Even setting aside the direction requirement, neither orientation showed enough joint quoted room. This five-minute sample provides no estimate of a ten-minute return, lifetime win probability or fill on Delta. [Decision results](direct_bbo_results.json.gz)

| Public channel | Timestamped quote updates recorded | Decisions with event chronology / 300 |
|---|---:|---:|
| Coinbase BTC | 23,549 | 300 |
| Coinbase ETH | 3,023 | 300 |
| Kraken BTC | 17,114 | 300 |
| Kraken ETH | 13,599 | 300 |

Both venues acknowledged both products. Coinbase publishes best bid and ask with match events and can batch cascading matches. Its timestamp establishes the timing of a market match with a bundled quote; the time of the last order-book change remains unknown. Kraken explicitly confirmed its best-bid/offer-change trigger and supplied the ticker data timestamp. The results establish what this observer could see, subject to exchange time attribution, two clock providers, 500 ppm drift and millisecond callback resolution. They cannot establish which venue's matching engine first moved. [Coinbase feed semantics](https://docs.cdp.coinbase.com/exchange/websocket-feed/channels) · [Kraken feed semantics](https://docs.kraken.com/exchange/api-reference/spot-websocket-v2/ticker)

The capture ended at its registered deadline, with five two-provider clock rounds, 57,603 recorder events and a 25,755,289-byte public callback log. The log records decoded JSON messages and the order in which the callback recorder processed them. Its SHA-256 is `e5b058a84592327966242eba2eb64e022ee5694b3f451bcf5ee63eea777740fe`. The compact inputs retain every quote that could be selected by the frozen time rule, adjacent excluded observations, the complete-stream counts and hashes, feed controls, and original clock replies. All 300 classifications matched a second implementation run against the full callback log. [Portable evidence](direct_bbo_inputs.json.gz) · [Verification](direct_bbo_checks.py)

Run `python -B direct_bbo_checks.py` in this directory to reproduce the portable checks. Add `--raw` to independently rescore against the original callback log on the recording machine. `python -B direct_bbo_replay.py` compares the published decisions against a fresh replay. The historical archive attempt has separate coverage and provenance. [Historical source check](dual_venue_quote_readout.md)
