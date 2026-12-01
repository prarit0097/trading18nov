# FMZ #5661 KuMEX signed trade archive and clock evidence

The archived script requests public candles from the former KuMEX Kitchen endpoint and admits the final candle only if its timestamp equals the integer wall-clock second. It needs the author's external contract, timeframe, range threshold, leverage, lot size and sandbox setting. The original publisher chart and prior investigation establish an April 2020 candidate window. The config and order ledger remain unavailable. [FMZ publication](https://www.fmz.com/strategy/207155).

KuCoin's public trade and funding object listings start on January 1, 2023 for both BTCUSDM and BTCUSDTM. The literal old XBT-prefixed directories contain no trade objects. The 627 inverse and 32,455 linear archived trades reproduce the full daily OHLC and lot volume of classic API XBTUSDM and XBTUSDTM, respectively. This verifies both archive-to-API market links on January 1. The public prints give market taker direction and cannot identify the operator's order or queue position. The trades and funding samples pass the exchange's MD5 receipts. [KuCoin archive](https://historical-data.kucoin.com/index.html?prefix=data/futures/daily/trades/), [KuCoin market trade schema](https://www.kucoin.com/docs-new/rest/futures-trading/market-data/get-trade-history), [KuCoin contract metadata](https://www.kucoin.com/docs-new/rest/futures-trading/market-data/get-symbol).

TradingView's UDF /history contract excludes the upper endpoint, so an implementation following that bound cannot satisfy the script's equality check. KuMEX's exact legacy inclusion rule remains unverified. Under an alternative opening-timestamp response model that includes a newly forming candle, the January 1 linear archive has 258 eligible 5-minute windows with 30 preceding candles and 82 with a print during the opening second. Backdating completed closes generates 20 buy branches before the unknown threshold. None of those 20 have a corresponding buy from the strict first-second tape. One different bin admits a first-second buy branch. Under the same 30-bar criterion the sparse inverse contract has only seven eligible windows, with zero first-second prints. These are market-timestamp upper bounds on data availability. They leave venue network and response delay unverified. [TradingView UDF](https://www.tradingview.com/charting-library-docs/latest/connecting_data/UDF/), [bar timestamps](https://www.tradingview.com/charting-library-docs/latest/connecting_data/Datafeed-Issues/).

The separately published SDK 2.0.0, 2.0.3 and 2.0.5 packages document a positive order size and all pass the strategy's negative short-close lot value directly to the request layer. The archived method check executes just the source function against a local receiver. It sends no request. The strategy does not set reduce-only or close order. SDK v2.0.0 omits an explicit order type and v2.0.3 and v2.0.5 set limit. Exact SDK used by the author and the actual historical server response remain unverified. [KuMEX SDK 2.0.0](https://pypi.org/project/kumex-python/2.0.0/), [2.0.3](https://pypi.org/project/kumex-python/2.0.3/), [2.0.5](https://pypi.org/project/kumex-python/2.0.5/).

The companion retains Pending, with zero scored results. Exact tape, original settings, response semantics and attributed fills are still required for source-aligned 2020 closes, net P&L and drawdown.

## Reproduce

Keep the original exported 5661.md beside the scripts. Its pinned hash is recorded in the JSON.

~~~powershell
python probe_kumex5661.py
python get_public_sdk5661.py
python list_kucoin_archive5661.py
python get_samples5661.py
python verify_kumex5661_r94.py
~~~

The first four steps fetch only public pages, archive listings, distribution packages and market files. The final script checks public artifact hashes, reaggregates signed market prints independently against classic API OHLC and volume, evaluates the initial-second clock sensitivity and checks local SDK parameter forwarding. Published archives and reports need no private information.
