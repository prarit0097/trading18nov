# FMZ #4426 Binance altcoin hedge

The same 19 traded symbols appear in the author's published bot and related notebook. BTC supplies the relative return benchmark. ETH is absent from the strategy universe. Genuine USD-M quotes cover all 19 traded instruments and the BTC benchmark. The bot and research notebook use different sizing and execution logic. [Published FMZ source](https://www.fmz.com/strategy/201963) · [Detailed evidence](../fmz-native-round74-4426-altcoin-hedge.json)

Run `python collect_hedge4426.py --folder <scratch-folder>` with Python 3.13, Requests and Beautiful Soup. Copy the detailed evidence report into that folder and run `python verify_hedge4426.py --folder <scratch-folder>`. The verifier replays price decisions using the captured receipt clock and checks failure branches against isolated fixtures.
