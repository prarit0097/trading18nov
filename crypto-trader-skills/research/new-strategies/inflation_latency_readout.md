# Would getting the CPI news sooner have helped?

**The native Delta five-second archive cannot answer this for the 11 signed CPI releases.** We tested entries five, thirty and sixty seconds after the original US CPI embargo, with a separate ten-minute exit for each. No event had a priceable four-coin basket at any delay on either Delta India venue. Net P&L and the difference between delays are unknown. The loss previously measured at one minute used one-minute candles. The five-second archive did not return the observations needed to reproduce even that delay on the same finer basis.

| Venue and BLS dates | Directed releases | Complete baskets at +5s | At +30s | At +60s | Same releases priced at all three |
| --- | ---: | ---: | ---: | ---: | ---: |
| Testnet, 2025 | 7 | 0 | 0 | 0 | 0 |
| Production, 2025 | 7 | 0 | 0 | 0 | 0 |
| Testnet, 2026 through Dec 2 | 4 | 0 | 0 | 0 | 0 |
| Production, 2026 through Dec 2 | 4 | 0 | 0 | 0 | 0 |

**Why coverage was zero.** The BTCUSD and ETHUSD trade queries were accepted. All 44 event-window responses (11 releases × 2 symbols × 2 venues) contained zero candles. Both venues explicitly restricted five-second data to the traded BTCUSD and ETHUSD identifiers. SOLUSD, XRPUSD and all four MARK: identifiers returned HTTP 400. We verified these restrictions at the first signed event of each year and at the prespecified control. The other release dates carry the confirmed restriction as a separate status. None of the symbols supplied a usable entry/exit pair, even considered alone. The source cannot establish feed-to-order speed or fill probability, and the release embargo is not a timestamp for local news receipt.

**Positive control.** From 14:05 through 14:16 UTC on November 23, 2026, the identical native endpoint and request length returned 133 BTC and 132 ETH bars on testnet; 132 and 31 respectively traded at least three contracts per bar. Production returned all 133 five-second bars for each symbol, all with volume of at least three contracts. This verifies endpoint availability for those two products at a recent control window. It does not supply missing event prices or establish a historical retention rule.

The [frozen protocol](inflation_latency_protocol.md) defines source, delays, ten-minute endpoints, whole-basket rules, conditional model costs and matched comparisons. The [84 raw response receipts](inflation_latency_market.json.gz) include public URLs, exact response bodies/HTTP codes and hashes for both venues. The [results](inflation_latency_results.json) preserve direct rejections, carried restrictions, successful empty history and controls per clock. The market pack’s SHA-256 is `6fc34f8c35118b038a0aa0d5297c2317d1f84df643bd950dfebd02d930213488`. Run `python -B inflation_latency.py` to replay it offline and `python -B -m unittest inflation_latency_checks -v` for the independent receipt and denominator audit plus synthetic threshold, delay and cost cases. No orders were sent.

