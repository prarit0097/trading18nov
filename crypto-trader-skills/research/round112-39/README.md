# Kraken direct quotes on two additional dates

The January 2021 and July 2022 tests cover four route-days. More than 8.38 million quote-event observations and 691,182 fixed 500 ms checks passed book presence and positive-quantity filters. No raw or freshness-qualified observation passed the original strict 0.0007 BTC per ETH gate. No original venue attribution, costs or orders are scored.

Copy the protocol and stage_and_screen39.py to a scratch folder. Run python -B stage_and_screen39.py with that scratch folder and the path to the [prior quote engine](../round98-39/verify_39_kraken.py). This uses NumPy and public data. The engine checks all captured gzip SHA-256 values and exact day and symbol bindings. [Kraken data archive](https://docs.tardis.dev/historical-data-details/kraken)
