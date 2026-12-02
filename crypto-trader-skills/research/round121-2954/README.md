# Dated ZigZag author chart

The December 2018 archive preserves an older version of the author’s chart asset. Its daily Bitstamp chart shows two readily legible examples where a Short transaction label matches the preceding Long amount. The current asset shows a different market and timeframe. [December 2018 chart archive](https://web.archive.org/web/20181203155522id_/https://s3.tradingview.com/6/6VfA6sTZ_mid.png)

The archived chart confirms the order-label pattern in those examples. Testing the FMZ release still requires its original weekly calculation clock, short setting and filled order ledger. [FMZ publisher source](https://www.fmz.com/strategy/430572)

With the retained receipts and captures in a scratch directory, run `python -B verify_archived_zigzag_chart.py CAPTURES PINNED_FMZ_SOURCE OUTPUT_JSON`. The verifier checks every saved response hash and the archive image dimensions. The market and labels were checked visually.
