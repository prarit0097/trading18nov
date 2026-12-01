# FMZ #4547 Ghost Trend

The earlier all-active Binance USD-M window provides 15-minute and 1-hour observations for the 51 authored instruments. The 15-minute reference produces three BTC and one ETH leader selections. The hourly reference produces none for either coin. The October archive carries SCUSDT placeholder candles after its June delisting. [Reproducible report](../fmz-native-round75-4547-ghost-trend.json) · [Binance delisting notice](https://www.binance.com/en/support/announcement/detail/6ce355dedc5d438abde7b5dc99b3a56d)

With Python 3.13 and Beautiful Soup, run `python collect_ghost4547.py --folder <scratch-folder>`. Put the report in that folder and run `python verify_ghost4547.py --folder <scratch-folder>`. The verifier checks the pinned Python, the dated archive checksums, candidate clock and first official trades. Executable quotes, exact candle timeframe and account adapter semantics remain pending.
