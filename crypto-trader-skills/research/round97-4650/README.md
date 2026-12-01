# FMZ #4650 minute-level order and session comparison

The source calculates a long limit 5% below the mean of the previous three daily OHLC4 values. It calls opposite-direction entries with literal zero at the 5% profit target and 2% stop. The original FMZ chart shows a terminal short. Its effective broker interpretation of zero remains unresolved. [Source publication](https://www.fmz.com/strategy/431665) · [Previous FMZ chart and template evidence](../round91-4650/fmz-native-round91-4650-template-terminal-short.md)

This comparison replays Binance USD-M BTC and ETH from December 31, 2022 at 16:00 UTC through November 8, 2023 at 16:00 UTC. Each submitted order uses fully completed daily data. The model reads minute prices, uses a fee-inclusive basis to arm the stop and target at the next daily decision, requires one price increment through limits, and applies one tick of impact to stop orders. It uses 1 basis point of fees per fill and assesses public funding at a scheduled boundary before same-minute fills. The source's opposing zero is tested as a rejection, a close to flat or a close plus one short unit. [FMZ Pine reference](https://www.fmz.com/doc/9293) · [Exchange archives](https://github.com/binance/binance-public-data)

| One-unit reversal diagnostic | UTC net P&L | UTC+8 net P&L |
|---|---:|---:|
| BTCUSDT | +623.45 USDT | −1,044.48 USDT |
| ETHUSDT | −8,794.62 USDT | +2,185.41 USDT |

The independently checked 16 scenario ledgers contain 282 completed position records across comparisons. The auditor recalculates cash and funding and verifies the first eligible minute after each effective order submission. Stop-first and take-first tie because no eligible minute touches both. The lower-timeframe prices establish the modeled crossing, while exact order queue and historical admission remain unverified.

An isolated four-case Piner 0.13.0 control closes the long with literal zero at either stop or target. The otherwise identical explicit one-unit control ends short. Both compiler backends agree. This result applies to the isolated runtime control. The original hosted strategy stays pending because the session clock and order semantics materially change the outcome. [Piner source](https://github.com/heyphat/piner)

## Reproduce

Use the checked monthly archive and February mark fallback described in the [Round 95 replay](../round95-2823/README.md). Get the pinned FMZ document to scratch using the source receipt from [Round 91](../round91-4650/fmz-native-round91-4650-template-terminal-short.json). Use Piner 0.13.0 locally to generate the isolated position control.

~~~text
node path/to/verify-zero4650.mjs path/to/piner-package
python path/to/replay4650.py path/to/4650.md path/to/market-archives path/to/round95-scratch path/to/round95-code
python path/to/verify-minute4650.py path/to/market-archives path/to/round95-scratch path/to/round95-code
~~~

[Verified diagnostic ledgers](fmz-native-round97-4650-minute-quantity-boundary.json)
