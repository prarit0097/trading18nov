# FMZ #5211 publisher account verification

Run the three scripts below from this evidence directory. The account script uses Pillow to read the original publisher PNG and Python's Decimal arithmetic to verify amount, fee and public funding ranges.

```powershell
python metadata5211.py
python account5211.py
python verify5211.py
```

Use the original page, screenshot and official Pine and account documentation listed in the report. The report lists all nine Binance Data Vision ZIP locations and SHA256 checksums. Retain each published `.CHECKSUM` beside the downloaded ZIP. Prefix `klines-` or `markPriceKlines-` to the corresponding local kline file and its checksum. The two rate histories use the public BTCUSDT funding endpoint with windows `1686787200000–1687564800000` and `1695513600000–1696464000000` and `limit=100`.

The archived publisher image and prior report pin the rightmost chart bar to a partial December 20, 2023 UTC candle. Six pixels per daily candle and exact color histograms locate four entry and exit marker buckets. The observed first horizontal net equity step is bounded using the straight line plot, with two pixels of tolerance. These bounds distinguish the original publisher chart from available compatibility controls.

The fee range assumes the displayed quantities are exact, all four legs have the same fee rate, and reported gross represents pure price P&L. The funding comparison retains all possible event subsets under a continuous full-size position within each marker's entry and exit day. Historical Binance rate responses omit settlement marks for these samples. Adjacent official minute mark-price intervals bound the missing prices.

The native entry and exit fills, the original maker/taker fee configuration, and the publisher's exact accounting entries are still missing. The report contains zero scored output rows.
