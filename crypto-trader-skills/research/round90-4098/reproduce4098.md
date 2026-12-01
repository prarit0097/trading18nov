# FMZ #4098 multi-timeframe strategy historical replay

The BTC witness comes from [FMZ publication 439199](https://www.fmz.com/strategy/439199) and its [published backtest screenshot](https://www.fmz.com/upload/asset/16b784a24e2c97c28cb.png). The unchanged source is the published repository archive pinned in the report and downloader. Official Binance trade, funding-rate and mark-price ZIP files are checked against exchange checksum sidecars. FMZ supplies a separately fetched data feed for a second implementation of the strategy's decision path.

Run these commands in an empty directory containing the five Python scripts. Python 3.11+ and Pillow are needed. The first command fetches public inputs and the remaining commands run offline.

    python fetch4098.py
    python state4098.py
    python cash4098.py
    python raster4098.py
    python assemble4098.py

The final command checks source and screenshot hashes, 370 readable BTC daily position samples, exact reported BTC gross and total commission, order paths and causal prefixes on the FMZ feed, full closed cohorts, and reconciled portable fee and funding accounting. Its two report JSON outputs give common-cost workbook rows and the underlying closed ledgers. Reuse matching public archives already present in prior research directories or download them into the working directory. Input hashes remain in the evidence report.

The native screenshot prints 218 BTC execution events, 13,626.282 USDT gross closeout P&L, 651.76331 USDT commission, 11,860.637448914 USDT estimated returns, 10.996% marked drawdown and no terminal open position. The source-derived BTC replay covers 109 complete trades and reproduces the observed position path, gross and commission exactly. One USD-M ETH contract-size transfer, expressed as 1 ETH at the same fixed base-unit rule, closes 114 comparable trades with no terminal exposure. Neither scope uses account or order APIs. The common workbook uses modeled 5 bps taker commission per side, source-recovered 0.001 absolute price adjustment per simulated fill, and exchange funding. The report preserves the publisher basis separately. A 0.0990975311 USDT difference to the displayed BTC estimated return remains attributable only with original simulator funding detail.
