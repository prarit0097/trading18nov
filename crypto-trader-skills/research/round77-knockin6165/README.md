# OKX #6165 fixed-coupon BTC knock-in

The two original OKX indexes imply different delivery counts under the published illustrative strikes. Both yield zero delivery scenarios when the barriers are calculated as the displayed percentages of each entry index. Accepted pricing, coupon and settlement evidence remain missing.

Run `python verify_round77_okx_knockin6165.py` with the three JSON evidence files alongside the script. [Report](nonpine-round77-okx-btc-knockin-fixed-coupon-6165.json)
