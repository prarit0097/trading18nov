# Binance DAR listing order rules

Binance supported quote-sized spot market orders before the DAR listing, with an explicit per-symbol enablement rule. The November 4, 2021 opening announcement gives the time and four pairs. November 21 is the earliest retained capture with the DARUSDT setting enabled. A scored opening replay still needs the opening configuration, executable fills and costs. [Binance listing notice](https://www.binance.com/en/support/announcement/detail/28c68286fe9340cd97740774b4e13af9)

Use the source URLs and digests in `capture-receipts.json` to verify the retained response bodies. Run `python -B verify_dar1384_market_boundary.py PRIOR_REPORT CAPTURES`, passing the [Round 114 report](../round114-1384/fmz-native-round114-1384-spot-filter-boundary.json) and the directory containing the receipts and corresponding `.body` files.
