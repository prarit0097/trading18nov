# FMZ #4680 and #5463 reproduction

Copy these scripts into scratch. Save the exact pinned exports for #4680 and #5463 as 4680.md and 5463.md. The [coverage audit](../remaining-backtest-round66-coverage.json) records the pinned export URLs. Save publisher pages as publisher-4680.html and publisher-5463.html. Download the archives and check them against the SHA-256 values in the [replay report](../fmz-native-round66-copy-orders-4680-5463.json). Name them BTC-USD-210625-book.csv.gz, BTC-USD-210625-trades.csv.gz and BTC-USD-SWAP-book.csv.gz.

Run with Python 3.13 and Node from the scratch directory. Execute the replay in a network-disabled environment.

~~~text
python stage_copy4680.py
node copy4680.cjs input-copy.json.gz first-copy.json
node copy4680.cjs input-copy.json.gz repeat-copy.json
python verify_copy4680.py
~~~

The verifier independently reconstructs the virtual reference clock, checks visible quote capacity and reconciles inverse FIFO fills, fees and marked balances. The report distinguishes complete runs from order tails for which the displayed market did not provide sufficient evidence.
