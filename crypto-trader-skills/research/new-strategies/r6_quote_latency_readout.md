# Timing of four market reads through the existing Delta demo order path

Three read-only snapshots on December 3 around 06:04 UTC used the original IOC market reader on one authenticated India testnet connection. Each snapshot requested current product terms, configured leverage, the ticker and the book for all four coins. Only timestamps and public market fields were kept. The check ends at the joint return of the four requests. No order call is exposed by this measurement.

| Snapshot | Seconds to return the four markets | Coins passing timestamp, price and size checks at completion |
| --- | ---: | --- |
| 1 | 1.750 | SOL |
| 2 | 1.978 | None |
| 3 | 1.915 | None |

The native three-second freshness condition failed for at least one last-book-update timestamp and one ticker mark timestamp in each snapshot. Four-book reads at a different time or via another transport can produce different results. The complete live private controller would also have to verify direction, funding time, account state, buying power and protection of existing legs. No existing limit was changed. [Sanitized public field measurements](r6_quote_latency_results.json) · [Read-only check](r6_quote_latency.py)
