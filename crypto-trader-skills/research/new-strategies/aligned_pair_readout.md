# Four-coin books at the 05:35 UTC residual decision

On 3 December 2026, the ETHUSD book exceeded the registered three-second publication age at both fixed measurement times. BTCUSD, SOLUSD and XRPUSD passed at both times using the clock corrections available before each measurement. The four-coin entry and exit therefore have no executable portfolio price under the registered model.

| Public Delta India testnet book | Age at 05:35:30 UTC (ms) | Age at 05:45:30 UTC (ms) |
|---|---:|---:|
| BTCUSD | 420.394 | 1,639.301 |
| ETHUSD | 4,030.264 | 3,898.156 |
| SOLUSD | 486.407 | 2,754.402 |
| XRPUSD | 445.410 | 438.421 |

The original signal receipt independently reported seven of eight inputs and an incomplete response. It supplied no trade direction. Always-long could be evaluated for book availability. It failed on ETH. No P&L can be assigned to the strategy, its reverse, always-long, or any of the 16 four-coin direction combinations. There were zero research orders.

The recorder ran for 680 seconds on one connection and sealed four chunks containing 29,107 records, including 27,122 book updates. At entry the Google and Microsoft timing samples collected in advance supported a host clock adjustment of +195.519 to +256.672 ms under the registered drift allowance. At exit the corresponding interval was +198.043 to +260.201 ms. The test considered every plausible book at each endpoint. The later timing samples agreed with the earlier bounds and produced the same portfolio exclusions. The age calculation assumes the exchange timestamps use UTC and reflect publication in the documented sequence.

The earlier short recording showed that correcting host timing could recover four fresh books at 41 of its 70 measurement times. This ten-minute pair addresses a different question. ETH was already stale on the exchange publication clock at both fixed endpoints. Two observations cannot establish how frequently that happens. [Earlier recording](aligned_books_readout.md)

The publisher and independent verifier both replay the sealed evidence offline. Run `python aligned_pair.py` and `python aligned_pair_checks.py` from this directory. The independent verifier reproduced all six phase and timing-method classifications, the 24 symbol-level selections and the quote extrema. [Frozen protocol](aligned_pair_protocol.md) · [Portable evidence](aligned_pair_evidence.json.gz) · [Numerical results](aligned_pair_results.json) · [Independent checks](aligned_pair_checks.py)
