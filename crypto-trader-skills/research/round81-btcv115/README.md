# FMZ catalogue #115 BTC target-position follower

The [original FMZ publication](https://www.fmz.com/strategy/117202) displays the same Python body as the [pinned author export](https://github.com/fmzquant/strategies/blob/7853bb2bf262c4567ac238d3552d97f0e50cb801/BTC-V%E5%8F%8D%E7%AD%96%E7%95%A5.md). The [FMZ Python index](https://www.fmz.com/square/9/s%3Atag%3APython/1) labels it a tool. The parent campaign can exclude this client from standalone strategy scoring. No published historical target stream or producer was found.

The receiver treats each trading datagram as a symbol-to-target-holdings mapping. Its sole decision is the difference between 10% of that externally computed target and reported holdings. It uses the configured exchange object for both order sides. The current FMZ order documentation distinguishes positive-price limit orders from the negative-one market-order convention. [FMZ trading tutorial](https://www.fmz.com/bbs-topic/9091)

Run the verifier in a scratch directory containing these public sources.

| File | Public source |
|---|---|
| 115.md | [Pinned Markdown bytes](https://raw.githubusercontent.com/fmzquant/strategies/7853bb2bf262c4567ac238d3552d97f0e50cb801/BTC-V%E5%8F%8D%E7%AD%96%E7%95%A5.md) |
| strategy117202.html | [Original FMZ page](https://www.fmz.com/strategy/117202) |
| author.html | [FMZ author profile](https://www.fmz.com/user/8e13fa4489380f8531589af72649dc8c) |
| fmz-native-round81-115-btc-v-follower.json | Campaign evidence companion |

With Beautiful Soup installed, run `python verify_btcv115.py --folder <scratch>`. This validates source hashes, the equality of the FMZ preview and archive, source call sites, and three fixed local mechanics cases. The synthetic data tests only order routing and holdings behavior. The verifier loads two named functions from the digest-bound source into an in-memory environment and supplies mock account and datagram objects. It never starts the published main function or contacts its signal server. The result has no win rate, P&L or drawdown.
