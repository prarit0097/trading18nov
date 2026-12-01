# FMZ #2248 ETH and BTC historical evidence

Use Python 3.11+ with Pillow, BeautifulSoup and IANA time-zone data. Download the original Pine source and official Binance and EIA inputs with the fetch script. The public NYMEX comparison uses the browser download forms on https://trading-commodity.com/download/cl/. Download 60-minute candles between 2023-01-01 and 2023-11-16 as wti-60m.csv and the Raw contract prices daily file as wti-daily.csv. Browser download is the publisher-supported access route. The daily export dates can advance; verify matching rows through the analysis period. Raw files are input evidence and need not be redistributed.

    python fetch2248.py
    python verify2248.py

The second command checks the pinned source, author image, exact Binance market archive checksums, funding for all four original short holdings and no author close. It then tests as-of confirmation on a separate NYMEX oil proxy. Four H4 session phases and two higher-timeframe visibility conventions are explicit. The proxy timing discrepancy provides evidence against silently using generic WTI in place of the native USOIL input.

The publisher's native record opens one short of 1 BTC at 36,866.899 USDT at the first eligible three-minute open and does not close it. The chart's terminal traded close is 35,444.4, exactly accounting for the published unrealized P&L on that basis. Modeled public funding is within 0.008 USDT of the displayed return's funding residual. The original host's oil provider, session and causal gate remain unresolved.
