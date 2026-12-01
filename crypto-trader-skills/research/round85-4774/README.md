# FMZ #4774 weekly reference clock

The original FMZ chart shows weekly high and low bands changing at Thursday 00:00 UTC. Six readable transitions match the previous Thursday-to-Thursday BTC prices from both Binance 15-minute and 1-hour archives. Applying the Monday UTC convention used in the older diagnostic matches both levels for only one of the six transitions. The terminal candle time comes from the earlier independent publisher audit. [FMZ source and chart](https://www.fmz.com/strategy/442248) · [Earlier terminal audit](../fmz-round51-4774-publisher-evidence.json)

The verified clock resolves which historical threshold to use. The chart has nonzero short markers, while the documented default sends zero for that side. The original input values, interpretation of that order and complete fill sequence remain unverified. [Evidence](fmz-native-round85-4774-weekly-clock.json)

Download the pinned FMZ markdown and original PNG. Put the December 2023 and January 2024 BTCUSDT ZIPs and their Binance `.CHECKSUM` files in separate 15-minute and 1-hour scratch directories. The canonical evidence records the URLs and hashes. Run `python verify_4774_week.py <fmz-markdown> <original-PNG> <round51-evidence-JSON> <15m-directory> <1h-directory> <output-JSON>` with Pillow installed.
