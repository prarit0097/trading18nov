# BTC/CNY venue evidence

Two dated OKCoin notices establish the published closure timeline, with BTC/CNY scheduled to stop October 31 at 16:00 UTC. The September 14 venue homepage predates the known Huobi book by 13 hours, 18 minutes and 28.5 seconds. The homepage's BTC price and the nearest archived October market page's bid and ask lists are empty. No paired executable venue state or complete trade is scored.

The three input manifests contain the six public capture URLs and checksums. To reproduce, copy the verifier and manifests into an empty scratch directory and run python verify_4807_archive.py --fetch. The verifier requires exact archived response hashes. Non-reproducible network errors do not establish market-data absence.
