# FMZ #2823 RSI and SuperTrend publisher run

The original publisher chart shows a 50,000 USDT starting balance and −1,913.5301886550005 USDT estimated return, with 10.304% reported marked drawdown and an open position. Binance archive OHLC pins the terminal partial daily bar to the first 16 UTC hours of November 1, 2023. The publisher's returned account values and sampled 4-day lookahead behavior are documented separately. [Publisher chart and source](https://www.fmz.com/strategy/430974) · [Evidence](fmz-native-round85-2823-publisher-capital-clock.json)

Run `python stage_2823.py` and `python build_2823_report.py` from an isolated scratch directory with Python `requests` and the documented inputs. The same checksummed evidence reproduced in a fresh directory. The original open position and missing order ledger leave closed-trade results pending.
