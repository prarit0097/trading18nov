# FMZ #1384 DAR listing execution

Binance opened DAR trading at 08:00 UTC on November 4, 2021. The two available archived exchange-info responses are from November 21, 2021 and January 2, 2022. They confirm that all four listed pairs accept a quote amount for market orders on those dates. All 87,137 signed DARUSDT prints in the first 120 seconds fall on the tick and base-quantity grids shared by those responses. [Listing notice](https://www.binance.com/en/support/announcement/detail/28c68286fe9340cd97740774b4e13af9)

These post-listing filters corroborate the grid visible in the opening tape. The listing-day order book and matching order identifiers remain unavailable. A hypothetical fee charged in DAR would change the amount available to sell. The strategy's actual fee asset, order configuration and closed P&L remain unverified.

To reproduce, copy `issuer-dar-receipts.json` to a scratch folder. Fetch each dated exchange-info URL from the receipt into that folder using its capture timestamp and the `.body` extension. Fetch the signed trade ZIP and its `.CHECKSUM` sidecar from the listing archive URL in the result. Pass the input folder, trade ZIP, Round 110 quantity-witness JSON and a scratch output path to `verify_dar1384_spot_filters.py`. The verifier checks the raw capture hashes, embedded venue clocks, trade archive checksum sidecar and Decimal grid arithmetic.
