# KuMEX #5661 inverse BTC cohort

Before fetching trades, fix the first six freely available UTC month-start days after Tardis coverage for all KuCoin futures began on January 25, 2024. Use KuCoin's historical XBTUSDM Bitcoin inverse perpetual on February 1 through July 1, 2024. XBTUSDM is the contract named by the original KuMEX launch. Preserve this market and all six dates. Report an unavailable day without replacing it.

Start flat separately after the 30 completed five-minute warmup bars for each session. Use the earlier 35-bar request model and only completed histories and forming prints received by the end of the first second. Keep the valve symbolic, require a first eligible positive-size long with no earlier eligible order intent, and require a later exact-source positive-size exit without a same-call extra sell. Price limits use the source integer conversion. Check known author setup and wait 100 ms for a causal public quote only on a valid signal path. Treat title, original account settings, venue admission and hypothetical position states as separate from historical fills.

