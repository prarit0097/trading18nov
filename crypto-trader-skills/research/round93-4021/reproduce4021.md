# FMZ #4021 archived natural gas inputs and BTC/ETH replay

Run with Python 3.11+, BeautifulSoup and IANA time-zone data. Use the free browser download form on https://trading-commodity.com/download/ng/ to download 60-minute data from 2023-01-01 through 2024-01-17 as ng-60m.csv. Download Raw contract prices as ng-daily.csv. Keep these provider raw files local. The derived report names the source and includes input checksums. Daily export rows outside the research dates can vary by download date.

    python fetch4021.py
    python verify4021.py

The fetch script stages the pinned strategy, exchange files and checksum sidecars, government daily cross-check, and two official FMZ API market-data controls. The last command runs offline and regenerates the report. It checks exact Pine v2 default conditions, causal prefixes, source inversion, dated crypto fills under the stated proxy assumptions, and closed ledgers separately from ending open positions. No native score is emitted without the original NGAS feed and hosted scope.
