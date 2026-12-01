# FMZ #1013 original inputs and BTC/ETH sensitivity

Run with Python 3.11+ and BeautifulSoup. Windows can require the tzdata package.

    python fetch1013.py
    python verify1013.py

Use the two archived NYMEX prices from Round 92 or download again from the public browser page at https://trading-commodity.com/download/cl/. Select 60 minutes and 2023-01-01 through 2023-11-16 and save wti-60m.csv. Use Raw contract prices for wti-daily.csv. The fetch script copies the prior inputs when available and obtains the official Binance and EIA archives. Retain matching downloaded archive checksum files. The source SHA and full input checksums are in the evidence. The nightly provider repairs can change hashes without changing the relevant dated prices.

The 2023 FMZ publication makes its saved chart/base interval and reference string public. It comments out strategy(), which FMZ documents as optional. The unused sizing assignment cannot supply the actual size. Both active strategy.entry direction flags and 14/14 Stochastic RSI smoothing are locked to the source. The script compares 16 combinations of session grouping, causal versus early higher-timeframe publication and saved display clock. For each, it values closed and open crypto trades with identical costs and market archives. Metrics are an independently reproduced CL-proxy sensitivity. The native USOIL provider and the original hosted order/account state require separate evidence.
