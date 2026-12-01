# Supertrend and MACD historical replay

The original Pine script gates each change in local Supertrend with higher-timeframe Supertrend direction and a MACD versus signal check. Round 93 replays both directions using the most recent **completed** 120-minute input at each 5-minute decision, then applies the original 500-tick profit target and 400-tick stop. The original source and the FMZ port were compared in [Round 88](../round88-1985/README.md). [Original script](https://www.tradingview.com/script/Yal3QxFW-Super-Trend-2-MACD/) · [TradingView higher-timeframe policy](https://www.tradingview.com/pine-script-docs/v3/essential/context-switching-the-security-function/)

The Binance USD-M runs both cover January 27, 2024 at 16:00 UTC through February 3, 2024 at 16:00 UTC. The model uses 50,000 USDT initial equity, one base unit per position, 1 basis point in fees per fill and historical funding. Fill prices are modeled, with official aggregate prints used to check the ETH minute that touched both bracket levels and the BTC exit that shared a funding minute. Exchange queue position is unknown. Exact FMZ hosted fills remain unavailable.

| Market | Closed | Net win rate | Before fees | After fees | After funding | Closed net drawdown |
|---|---:|---:|---:|---:|---:|---:|
| BTCUSDT | 58 | 44.83% | +20.00 | −475.34 | −474.37 | 661.38 |
| ETHUSDT | 51 | 56.86% | +57.00 | +33.57 | +33.90 | 17.62 |

Amounts are in USDT. With 5.9 basis points of fees and 3 basis points of execution cost per leg, the same fills show −4,387.54 USDT for BTC and −151.17 USDT for ETH.

The published legacy Kraken ETH/USD 1-hour chart has 386 closed simulated positions. The 708 saved order records independently reconcile to those trades, and four sampled hour opens match the public Kraken tape after rounding. That saved run reports +33,534 USD at zero fee and uses legacy lookahead. The workbook's two result rows use completed higher-timeframe candles.

## Reproduce

Copy the Python scripts referenced in the Round 88 instructions into scratch and stage the Round 88 data there using its documented procedure. In a separate empty scratch directory, run this folder's `stage1985.py` to download the public page and market evidence. Run `python path/to/verify1985.py path/to/round88-scratch` there. The verifier checks source lineage, archive checksums, timing, fills and the independent balance reconciliation. The author chart is a live web response and its surrounding HTML can change over time. The report records the capture checksum and validates the embedded chart values.

[Canonical result and ledgers](fmz-round93-1985-confirmed-supertrend.json)
