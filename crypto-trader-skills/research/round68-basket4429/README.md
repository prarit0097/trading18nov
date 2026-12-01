# FMZ #4429 five-asset basket replay

Copy these scripts into scratch. Retrieve the pinned FMZ strategy as 4429.md and publisher page as publisher.html. Their hashes and the market data URLs are in the [canonical report](../fmz-native-round68-4429-five-market-basket.json). The only authored parameter override is the list of tradable symbols. The prior [default-basket control](../fmz-round60-4429-universe-evidence.json) documents the absence of default BTC and ETH orders.

For each BTCUSDT, ETHUSDT, LTCUSDT, XRPUSDT and ADAUSDT market, retrieve the 2020-06-01 snapshots, trades and observed funding timeline. The scripts read the following names with SYMBOL replaced by the market.

~~~text
SYMBOL-2020-06-01-quotes.csv.gz
SYMBOL-2020-06-01-book5.csv.gz
SYMBOL-trades-2020-06-01.zip
SYMBOL-trades-2020-06-01.zip.CHECKSUM
SYMBOL-2020-06-01-funding.csv.gz
~~~

Run with Python 3.13 and Node from scratch. Execute the Node commands in an offline process.

~~~text
python stage4429.py
node replay4429.cjs basket-input.json.gz first-basket.json
node replay4429.cjs basket-input.json.gz repeat-basket.json
python verify4429.py
~~~

The verifier reconstructs decision-time quote selection, checks placed-limit prices and visible size, then reconciles every fill and closed lot using decimal arithmetic. The main report records the strict input cap and carried-price sensitivities, with open positions retained at cutoff.
