# FMZ #5211 partial target and trailing-stop replay

The historical replay preserves the Pine v4 MACD, MFI, trend and RSI filters. Each UTC daily decision receives the most recent completed 5-minute OHLCV sample. The replay uses archived Binance BTCUSDT and ETHUSDT USD-M prices from December 15, 2022 through December 21, 2023 UTC. Entry conditioning begins at the saved start, with longer indicator warmup runs retained for comparison. [FMZ source](https://www.fmz.com/lang/en/strategy/436221) · [Pine historical intrabar sampling](https://www.tradingview.com/pine-script-docs/en/v5/concepts/Other_timeframes_and_data.html/) · [Pine v4 order rules](https://www.tradingview.com/pine-script-docs/v4/essential/strategies/)

The model places its entry at the next available open. The 1.3% trailing distance uses the original signal price, and the ATR close uses the latest raw signal price and the declared multiplier. The initial trail waits for the entry fill. TP1 waits for the next daily recalculation with an available average entry price. At that recalculation the model allocates the 20% target first and assigns the remaining quantity to the trail. A second model preserves the earlier reservation, so the report exposes the effect of that choice.

| Market | Closed positions | Net win rate | Gross P&L | After fees | After funding | Max closed drawdown |
|---|---:|---:|---:|---:|---:|---:|
| BTCUSDT | 2 | 100% | 2,030.77 | 1,889.02 | 1,873.37 | 0.00 |
| ETHUSDT | 2 | 100% | 1,285.11 | 1,143.53 | 1,136.51 | 0.00 |

Amounts are in USDT. The model starts with 50,000 USDT, sizes from available equity less commission, charges the script's 7 basis points per fill and uses official funding rates with hourly mark opens. It models market and limit fills without additional slippage. The drawdown uses closed equity. Two wins per market give little evidence about the strategy's future win rate.

Both within-minute price orders produced the same final scores. Binance signed trades identified the low-first lane for the October BTC closing minute. The 28,365.20 peak printed at 22:17:57.530 UTC on October 1. The first valid 28,014.00 stop crossing was at 22:18:05.818. The independent audit checks that each stop crossing follows its recorded activating peak and that side-filtered volume can reach every modeled quantity. Three of the four stop exits require lower prices to reach full size on the tape. The report records that volume-weighted price alongside the model price. Exact queue position, fills and fees for the hosted FMZ run remain unavailable. The BTC replay matches both published opening dates. One model exit falls in a different UTC day and the P&L differs. [Previous FMZ account reconstruction](../round88-5211/reproduce5211.md) · [Archived exchange data format](https://github.com/binance/binance-public-data)

## Reproduce

Use Python 3.11 or later. Download the original Pine source to a scratch directory as described in the earlier FMZ reconstruction. From an empty scratch directory, use the scripts here to stage, replay and verify the price and funding sources. Keep the raw archives in scratch.

~~~text
python path/to/stage5211.py
python path/to/stage5211.py --minute-only
python path/to/replay5211.py path/to/source5211.pine
python path/to/verify5211.py
~~~

[Verified replay, settlement and signed trade evidence](fmz-round94-5211-causal-partial-trail.json)
