# FMZ #5004 publisher capital and backtest clock

The publisher's BTC screenshot shows a 50,000 USDT starting balance, 12 trade events and a displayed 4,974.058842336002 USDT estimated return. Its final OHLC matches Binance's official USD-M 1-hour candle and all four constituent 15-minute bars. The screenshot start and update clocks align with UTC+8. The 0.000% field is FMZ's rounded profit-series drawdown. A 24.2027206710025 USDT difference between estimated return and closeout P&L less displayed commission remains unitemized.

The archived BTC and ETH windows verify six and eight eligible price-reach hours respectively. These observations establish that the market crossed eligible levels. The exact native fills, broker settings, funding attribution, closed-trade win rate and intratrade equity remain unverified. [Canonical evidence](fmz-native-round83-5004-publisher-capital-clock.json)

Copy the two scripts to an isolated scratch folder. Run `python stage_5004.py` and `python build_5004_report.py`. The report records the original document, image and market archive hashes. The reproduction reads public data and does not require any exchange account.
