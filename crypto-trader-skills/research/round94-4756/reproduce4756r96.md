# FMZ #4756 dated BTC and ETH liquidation route check

FMZ history for June 1, 2021 independently maps BTC_USD and ETH_USD to the coin-margined perpetuals with 100 USD and 10 USD face values. The author embeds BTC_USDT and ETH_USDT, which FMZ maps to separate linear USDT contracts. The balance matcher instead searches for the exact _USD label. The source always dials fstream. With the default API flag, the embedded linear labels append an extra t. Switching that flag fixes the linear stream names while the balance match remains absent. Selecting an inverse market alias enables matching coin collateral and produces a valid linear signal symbol with the default flag, but still emits no exchange-native inverse liquidation subscription.

The public exact-date Binance liquidation snapshots tested return 404 for all four instruments. Tardis public exchange captures supply the four product identities and time-ordered liquidation, quote and print data. The two inverse contracts' public Binance historical funding rate endpoint confirms that funding occurred at 00:00:00.018 and 08:00:00.007 UTC.

A four-minute offline diagnostics suite tests 24 combinations of asset, signal family, startup phase and close-to-open latency. The 61-second ETH linear signal / inverse execution case has a three-contract long entry at 00:01:17 and a close at 00:02:21 UTC. The displayed prices were 2696.02 at entry and 2719.64 at close. Exchange-native signed prints in the next 250ms independently show 125 contracts bought at 2696.02 and 39 sold at 2719.37. The latter shows liquidity for more than the six modeled contracts at a worse price. Exact BBO execution remains hypothetical. The modeled closed cohort is +0.000085562965 ETH after the documented dated 0.05% per-side fee. Using the later signed exit print as a sensitivity gives +0.000084467187 ETH. The short remains open at cutoff and its mark is separate. The earlier-start cases overlap the possible funding posting window, so their affected net metrics remain empty.

The strategy publication describes a COIN-M-only deployment without backtest support. The bounded cross-market alternate uses a modeled collateral account and an immediate fill/close helper. The exact original CloseAmount helper, compatible route and closed order ledger remain pending. The alternate does not populate score metrics. [Author](https://www.fmz.com/strategy/323894) · [Historical taker schedule](https://www.binance.com/en-NG/support/announcement/detail/18a3602534d744e4966673b953b55257) · [Binance contract units](https://www.binance.com/en-AE/support/faq/detail/85eac2bba0b342819122dc9bd4745e9b).

## Reproduce

Run from this scratch directory with Python 3.11 or newer. Exact June 1 BTC feed prefixes and pinned source are reused from ../../round76/liquidation4756/fresh. Their hashes and all data provider URLs are in the report.

    python fetch4756r96.py
    python fetch-fmz4756.py
    python official-funding4756.py
    python -B verify4756r96.py
    python -B audit4756r96.py

FMZ history response request-timing metadata may differ on later downloads. The raw captures stay local. The report records no user-account access, exchange orders or shared file changes.

Report SHA256 2b3efb4ec026ae95ac69a0b3cf316cf7e56d3d86f24fcd05ca9e33ecc99198ca.
