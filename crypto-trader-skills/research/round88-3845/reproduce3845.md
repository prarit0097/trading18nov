# FMZ #3845 NGAS and BTC attribution

The catalogue trades BTCUSDT perpetuals on one-minute bars. It uses `NGAS` daily and four-hour filters and supplies no exchange prefix or contract. The 2015 TradingView source uses the same expressions from a four-hour AMEX UGAZ chart. Pine changed the historical higher-timeframe merge default between the original v2 and FMZ v4 listings.

From this directory, with BeautifulSoup available, run the following commands. The first command identifies the code publicly released with the TradingView page. The second corroborates the publisher's screenshot against the Binance USD-M archives. The third checks the separate regulator settlement proxy. The last command verifies and writes the pending-only report.

```powershell
python author3845.py
python price3845.py
python proxy3845.py
python verify3845.py
```

The report gives the official market-data ZIP links and SHA256 values. Keep the archive checksums beside each input. The direct rate history was queried for `symbol=BTCUSDT`, `startTime=1704672000000`, `endTime=1705449600000` and `limit=100`. The EIA history and all published source links are listed in the report. The current public winter schedule is informative but its version does not attest to the 2024 host calendar. [FXCM winter CFD schedule](https://assets.fxcm.com/hk/doc/CFDTradingHours-vn.pdf)

The BTC native receipt displays one open short and zero closes. Its first and final minute, margin-based notional model, entry commission and signed public funding are reconciled where the archived evidence supports them. The terminal unrealized P&L does not match the official final-minute mark under the simple one-BTC model. The original run's mark snapshot and order log remain unavailable.

The regulator daily close proxy is a separate sensitivity. It would suppress the initial short even if its unknown four-hour gate were bearish. The result gives no closed-performance score and does not establish the original FMZ external provider.
