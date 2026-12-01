# FMZ #4629 Binance index hedge

The authored bot contains 24 USD-M symbols. The exact price and relative-index logic produces pre-sizing signals on a 16-minute historical sample. The native backtest entry returns before setup and the available mock path leaves required state uninitialized. Its published stop branch leaves an existing position open in the fixture. [Publisher strategy](https://www.fmz.com/strategy/322094) · [Detailed evidence](../fmz-native-round74-4629-index-hedge.json)

Use Python 3.13 with Requests, pandas and Beautiful Soup. Run `python collect_index4629.py --folder <scratch-folder>`, copy the detailed report into the scratch folder, and then run `python verify_index4629.py --folder <scratch-folder>`. The replay checks receipt-time joins, pre-size signals, and displayed BBO capacity. Capacity is an observation about the historical quotes.
