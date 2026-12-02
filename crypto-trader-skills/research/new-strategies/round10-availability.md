# Forced-liquidation history and four-coin Delta coverage

**Verified overlap was zero days.** Binance publishes dated, side-labeled forced-order snapshots for COIN-M perpetuals. The archive ended in October 2024. Across its entire date range, the Delta India demo endpoint returned zero five-minute BTCUSD candles. BTC is a required leg of the four-coin basket. Consequently this investigation ends at data availability, before registering a trading rule or estimating P&L.

| Binance COIN-M perpetual | Daily liquidation ZIPs listed | First UTC date | Last UTC date |
| --- | ---: | --- | --- |
| BTCUSD_PERP | 472 | 2023-06-25 | 2024-10-14 |
| ETHUSD_PERP | 474 | 2023-06-25 | 2024-10-14 |
| SOLUSD_PERP | 455 | 2023-06-25 | 2024-10-14 |
| XRPUSD_PERP | 389 | 2023-06-25 | 2024-10-13 |

Exactly **380 dates** had files for all four instruments. For each contract, the final ZIP matched its published SHA-256 checksum. The parsed CSV included the exchange timestamp in milliseconds, forced order side, original quantity, last-fill quantity, cumulative fill quantity, prices and order status. An event’s timestamp does not establish when a local trading system received it. The public USD-M daily and monthly directory listings had no liquidation-snapshot category. [Binance COIN-M archive](https://data.binance.vision/?prefix=data/futures/cm/daily/liquidationSnapshot/) · [USD-M daily index](https://data.binance.vision/?prefix=data/futures/um/daily/)

**Delta coverage check.** The script queried BTCUSD at five-minute resolution in 96 consecutive windows of at most five days, covering June 25, 2023 through October 14, 2024 inclusive. Every request succeeded with zero records. A separate daily-resolution check across the entire period returned zero rows for each of the four contracts. As a positive control, the same demo API returned all 288 five-minute candles for each symbol on August 16, 2026. That date falls within the historical research windows and outside the Binance liquidation archive. [Delta demo candle endpoint](https://cdn-ind.testnet.deltaex.org/v2/history/candles?symbol=BTCUSD&resolution=5m&start=1786838400&end=1786924799)

**Bybit check.** The public directory lists trades, spot data, index series and MetaTrader candles. Twelve actual USDT perpetual trade files were sampled across four coins on July 16, August 16 and September 16, 2026. All had trade timestamps, side, size, price, ordinary trade identifiers and an RPI field. None identified a forced liquidation. Bybit also documents a dedicated real-time liquidation feed with event time, position side and executed size. We found no dated download for that stream in the verified official public archive. Ordinary trade direction cannot establish a forced close. [Bybit archive](https://public.bybit.com/) · [Bybit liquidation feed](https://bybit-exchange.github.io/docs/v5/websocket/public/all-liquidation)

There is no measured trade count, win rate, drawdown or return for this hypothesis. An official dated event feed overlapping the Delta tape, or contemporaneous collection of both feeds for a new period, would change that conclusion. [Machine-readable source checks](round10-availability.json) · [Reproduction script](round10-availability.py)
