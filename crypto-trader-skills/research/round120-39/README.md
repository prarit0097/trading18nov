# ETH/BTC triangle across two additional market days

Twenty-eight checked public quote captures support 42 route-days on June 1 and December 1, 2021 UTC. Every route pairs the direct ETH/BTC spot market with both USDT markets on one other venue. Across 104,777,516 usable receipt-time checks, the biggest gap was 0.00069631 BTC per ETH. No fixed or event-time check passed the source’s strict 0.0007 entry gate. The biggest gap also passes the five-second timestamp sensitivity. [FMZ strategy](https://www.fmz.com/strategy/144257) · [Public quote archive](https://docs.tardis.dev/downloadable-csv-files)

Copy `protocol.md` into an empty scratch directory. Run `python -B intake39.py ../round81-triangle39 SCRATCH` with NumPy and Requests installed, then run `python -B pack39.py SCRATCH`. Input URLs and checksums are in the compact report. The report separates alternate venue tests from the original strategy’s account and fill history.
