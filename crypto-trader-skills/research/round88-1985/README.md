# FMZ #1985 Supertrend source and broker evidence

The earlier TradingView publication identifies the source and original sizing. The terminal chart candle anchors the FMZ window to January 27 16:00 through February 3 16:00 UTC. Independent volume-axis decoding recovers 182 units of trade activity over 73 hours. The tested BTC timing policies produce 116 to 136 order legs, and no one-minute bar touches both bracket boundaries. The mismatch persists with both verified warmup lengths. [FMZ publication](https://www.fmz.com/strategy/441065) · [TradingView publication](https://www.tradingview.com/script/Yal3QxFW/)

A short funding credit of approximately 4.26 USDT is consistent with the publisher account residual. The exact host merge clock, broker fills and funding entries remain unverified. The evidence has no scored rows.

Run `python stage_1985.py`, `python probe_1985.py`, `python bracket_1985.py` and `python build_1985_report.py` in that order, using Python with requests and Pillow. The report includes source and archive digests. [Verification evidence](fmz-native-round88-1985-publisher-clock-lineage-blocker.json)
