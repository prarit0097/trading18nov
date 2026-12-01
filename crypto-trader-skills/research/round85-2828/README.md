# FMZ #2828 RSI and retro-weighted moving average

The publisher's Binance BTCUSDT simulator screenshot shows 50,000 USDT in initial assets. It reports eight host trades, 4,528.298389 USDT closeout P&L, 41.706641007 USDT commission, 3,558.766780726 USDT estimated return and 14.342% marked drawdown. Four colored position episodes and their intervening P&L plateaus show two positive and two negative outcomes. The final flat state is visible. FMZ documents that funding contributes to the account profit curve. The exact original settlement ledger remains unavailable. [Publisher source](https://www.fmz.com/lang/en/strategy/436501) · [Publisher results screenshot](https://www.fmz.com/upload/asset/1234b37627725a57fb0.png) · [FMZ reporting semantics](https://www.fmz.com/bbs-topic/10145)

The final chart's partial December 5 BTC OHLC exactly matches the exchange archive through 21:29 UTC. The captured volume differs by 0.136 BTC. The saved 05:20 local end maps to 21:20 UTC under UTC+08 and the observed partial candle cannot determine why the chart is ten minutes later. [FMZ saved settings](https://www.fmz.com/user-guide/backtesting-system/backtest-configuration-and-saving) · [Binance minute archive](https://data.binance.vision/data/futures/um/daily/klines/BTCUSDT/1m/BTCUSDT-1m-2023-12-05.zip)

The scored replay applies the verified starting balance to a portable Pine runtime. It uses 45 prior calendar days to initialize indicators, daily decisions and Binance hourly candles for bracket execution. The repair moves 50,000 into the supported declaration and removes two display-only calls. The archived 0.18% commission per side and three ticks of adverse slippage remain active. Independent Wilder RSI, ATR, weighted price, order-size and bracket calculations match. Both markets settle all positions. The original simulator and this portable recipe have separate cost and timing evidence. [FMZ Pine properties](https://www.fmz.com/doc/9293) · [Binance archives](https://data.binance.vision/)

| Perpetual | Wins / closes | Gross USDT | After fees USDT | Funding estimate USDT | Net USDT | Closed net drawdown USDT |
|---|---:|---:|---:|---:|---:|---:|
| BTCUSDT | 2 / 4 | 7,348.23 | 6,583.98 | −946.19 | 5,637.79 | 6,825.08 |
| ETHUSDT | 2 / 4 | 5,038.54 | 4,326.74 | −1,769.05 | 2,557.69 | 13,071.45 |

The post-trade funding ledger holds order sizes fixed and uses public rates with a same-hour mark-price proxy when the venue row lacked a mark. Funding-day clock ties and hour price ranges are recorded. Drawdown percentages in the workbook use 50,000 USDT as the denominator. The evidence gives the previous-peak ratio separately. [Binance funding API](https://developers.binance.com/docs/derivatives/usds-margined-futures/market-data/rest-api/Get-Funding-Rate-History)

Stage the exact source, archive files and compatible runtime named in the evidence. Override the default paths with FMZ2828_HOURLY_ARCHIVES and FMZ2828_PINE_RUNTIME if your folders differ. Run `python replay_fmz2828_r85.py`, then `python independent_fmz2828_fills.py`, then `python verify_fmz2828_r85.py`. The evidence file records the raw runtime and independent fill receipt checksums.
