# FMZ #2823 RSI and SuperTrend historical replay

The source offers a Fixed D option for both the RSI and SuperTrend calculations. This replay selects both daily options and keeps the original direction filters, 30% equity sizing, 1% profit target on 5% of the position, and daily SuperTrend close. The data runs from January 1 to November 1, 2023 at 16:00 UTC. Binance BTCUSDT and ETHUSDT USD-M data provide the prices and funding. [FMZ source](https://www.fmz.com/strategy/430974) · [Binance archive](https://github.com/binance/binance-public-data)

| Market | Closed | Open at cutoff | Net win rate | Gross P&L | After fees | After all modeled costs and funding | Max closed drawdown |
|---|---:|---:|---:|---:|---:|---:|---:|
| BTCUSDT | 13 | 1 | 30.77% | −2,808.11 | −2,905.56 | −3,097.04 | 4,901.21 |
| ETHUSDT | 11 | 1 | 36.36% | −1,363.49 | −1,445.21 | −1,622.01 | 4,638.03 |

Amounts are in USDT. Each run starts at 50,000 USDT and uses 2.5 basis points of fees per fill and one tick of slippage on market fills. The indicators warm up from June 2022, and the trading replay starts flat. The nested RSI uses one additional completed context bar. The independent verification changes all future candle values and confirms that earlier trade decisions stay the same.

The main model gives each entry one partial limit order once the entry price is visible at a daily recalculation. A favorable price gap can improve the modeled limit fill to the minute's opening price. An independent pass checks the next opens for market fills and the first eligible minute for every partial target. Extra runs test a cold start, disabled targets and daily same-ID target rearming. They also cover all four UTC timing phases for completed 4-day candles. All sixteen runs lose after modeled costs and funding. The native FMZ Auto 4D timing and exact fills remain unverified. [Earlier publisher evidence](../round94-2823/fmz-native-round94-2823-archive-terminal-quote.md) · [TradingView exit reference](https://www.tradingview.com/pine-script-docs/v4/essential/strategies/)

Funding is assessed before modeled fills at the same rounded timestamp. Some reported funding timestamps differ by milliseconds. The receipt bounds how much reversing that execution priority could change quoted results. The drawdown column uses fully closed positions. Open exposures and their realized partial fills are recorded in the report.

## Reproduce

Stage monthly Binance data in an isolated directory using the [Round 94 downloader](../round94-5211/stage5211.py), once with defaults and once with `--minute-only`. Use the exact source URL and checksum in the [published provenance](../round85-2823/fmz-native-round85-2823-publisher-capital-clock.json). In a separate working directory run:

~~~text
python path/to/stage_extra2823.py
python path/to/replay2823.py path/to/source2823.md path/to/round94-market-data
python path/to/verify_fixed2823.py path/to/round94-market-data
~~~

[Verified replay and settlement checks](fmz-round95-2823-fixed-daily-and-confirmed-4d.json)
