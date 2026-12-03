# Do the two largest testnet SOL price gaps appear on production?

The matched horizon replay contained 158 large-gap modeled leg occurrences. They represent 80 distinct market/minute quotes, of which 79 were SOL and one was XRP. The two largest SOL valuation shifts were chosen for an exact same-minute venue check. Fresh public demo history reproduced the originally archived candles. The public production responses showed trade opens close to production marks.

| UTC minute | Demo traded open | Demo mark open | Production traded open | Production mark open |
|---|---:|---:|---:|---:|
| June 8, 15:15 | $137.9933 | $69.00583 | $67.7730 | $67.77638 |
| July 12, 12:15 | $153.8839 | $76.99695 | $77.0531 | $77.05162 |

Trade-to-mark deviations were 9,997.34 and 9,985.71 basis points on demo, versus 0.50 and 0.19 basis points on production. Those two observations are therefore venue-specific discrepancies in public history. The recorded traded volumes (273 and 560 demo contracts) cannot prove an executable price for the particular protected entry or exit. Preserve those original model observations and account statistics. Use actual two-sided public books for prospective execution validation; retain archived mark valuations only for sensitivity analysis.

[Original sensitivity](deadline_mark_sensitivity_readout.md) · [Exact public HTTP responses and checksums](demo_print_crosscheck.json.gz) · [Verifiable cross-venue replay](demo_print_crosscheck.py)
