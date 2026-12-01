# Remaining strategy backtests, round 81

Two strategies gained scored historical scopes. One published order follower was excluded from standalone scoring, and two pending cases gained independently verified evidence. Of the original 785 cases, **420 have tested scopes, 304 have documented exclusions, and 61 remain pending**. The original workbook gained three result rows and now includes 5,772 tested catalogue entries.

## Tested scopes

- **#5983, Hummingbot PMM V1.** The December 1, 2020 stress replay kept the original 1% spreads and one-unit spot orders. One BTC inventory cycle recorded **−887.51 USDT gross**, **75.84243 USDT fees**, and **−963.35243 USDT net**. Three ETH cycles recorded **−38.93 USDT gross**, **3.53989 USDT fees**, and **−42.46989 USDT net**. Closed drawdown equals the net loss in each sleeve. One subsequent sale from the starting BTC inventory remained unmatched. All 165 used prints were independently reconciled, alongside the causally available quotes at each filled order's source decision and modeled receipt. The archived quote gaps earlier in the day remain documented. [Evidence and reproduction](round81-pmm5983/README.md)
- **#5974, Hummingbot Full Trading Example.** The documented live action queue drove the unchanged example controller with an isolated 360-second interval. One ETH/USDT perpetual order closed at the original 300-second time limit. Gross P&L was **+0.027 USDT**, fees were **0.1577865 USDT**, and net P&L was **−0.1307865 USDT**. Closed drawdown was 0.1307865 USDT and modeled mark drawdown was 0.20375 USDT. The default one-second loop generates additional orders, while the pinned backtester does not consume the action queue. Neither path has a full-session score. [Evidence and reproduction](round81-action5974/reproduce5974.md)

## Documented exclusion

- **#115, FMZ BTC-V.** The pinned publication contains a BTC target-position follower. It takes its desired holdings from an external producer. The source does not include the reversal rule or a historical target stream. Three socket-free source fixtures verified its instruction routing and position behavior. [Evidence and reproduction](round81-btcv115/README.md)

## Pending scopes

- **#39, FMZ spot triangle hedge.** No valid quote reached the original 0.0007 BTC per ETH trigger across 36 venue and date combinations. The closest receipt-clock candidate included a Coinbase message whose native event was more than four hours old. A tighter native-clock comparison also produced zero triggers. Controlled source tests reproduced profit reporting after a failed third leg. [Evidence and reproduction](round81-triangle39/README.md)
- **#1384, FMZ Binance listing strategy.** Six checksum-verified Binance tapes confirm the actual opening trade times. Twelve offline clock tests verified the five buy requests and the one optional partial sell request. The original order book, account fills, fees, and full exit remain unavailable. [Evidence and reproduction](round81-listing1384/README.md)

## Verification

The [coverage audit](remaining-backtest-round81-coverage.json) accounts for all 64 cases pending at the start of the round. The three scored results were independently reconciled. The repository suite passed 342 tests and 89 subtests. Both Delta Demo entry holds were present.
