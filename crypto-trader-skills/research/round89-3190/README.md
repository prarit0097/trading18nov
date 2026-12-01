# FMZ #3190 upstream rate-of-change backtest

The original TradingView publication uses Bitstamp BTCUSD daily candles, a 365-day rate of change, a 180 bubble threshold, a 6% protective stop, and a 1,000 USD starting balance. The published simulator records 56 fills, 33 closed positions and one open long. The article counts all 34 position records as closed. The FMZ Binance perpetual fork uses a separate configuration and its publisher snapshot has zero closed trades. [Original author publication](https://www.tradingview.com/script/l2nAUB2f/) · [FMZ fork](https://www.fmz.com/lang/en/strategy/435134)

| Historical scope | Closed | Net win rate | Gross P&L USD | Closed fees USD | Net P&L USD | Closed drawdown USD | Closed peak-relative drawdown |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| BTCUSD exact author simulation | 33 | 30.30% | 25,892.60 | 460.96 | 25,431.64 | 1,644.73 | 32.64% |
| ETHUSD author-rule transfer | 39 | 28.21% | 10,585.29 | 513.29 | 10,072.00 | 2,222.68 | 29.14% |

The spreadsheet's drawdown percentage divides the absolute closed drawdown by the 1,000 USD starting balance. Later profits make a drawdown larger than the starting balance possible. The peak-relative figures above use a different denominator.

Both rows include 0.18% commissions per side and three adverse simulation ticks in their prices. The stored BTC chart has a one-dollar tick. ETH uses an explicitly modeled one-cent tick; using a one-dollar tick instead leaves 39 closes and reduces modeled net P&L to 7,040.50 USD. Both scopes use synthetic shorts with zero configured margin, funding and borrow costs. They keep one open position separate from closed results.

All BTC order times, prices, quantities and individual P&L values reconcile between the author's public native journal and an independent causal implementation. The one mirror discrepancy on 2020-07-27 is corroborated by a second archived daily open. The original raw stop trigger and directional rounding also reproduce the exact 2017-04-20 stop. All 61 ETH order fills, 39 closed positions, and 2,196 daily equity observations match an independent execution of the original Pine source. Seven clipped historical prefixes verify the ETH signal clock. [Bitstamp OHLC documentation](https://www.bitstamp.net/api/#tag/Market-info/operation/GetOHLCData) · [TradingView order model](https://www.tradingview.com/pine-script-docs/concepts/strategies/)

## Reproduction

Use Python, the pinned archived public page and source, and the three historic market files identified by URL and SHA-256 in the evidence JSON. The ETH verifier uses the pinned campaign Pine Compat runtime. Set `FMZ3190_PINE_RUNTIME` if that runtime is in another directory.

```powershell
python -B verify_primary_3190_r89.py
python -B replay_decimal_3190_r89.py
python -B verify_eth_3190_r89.py
python -B assemble_3190_report_r89.py
```
