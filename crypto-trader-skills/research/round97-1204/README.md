# FMZ #1204 Binance triangular hedge

The July 1, 2022 ETHDAI, ETHBTC and BTCDAI replay found a hypothetical two-ETH maker fill using strict lower signed sell prints. All 19,273 maker-market events in the daily capture matched Binance's signed public records. Two no-network runs of the pinned JavaScript produced byte-identical evidence.

The published Test setting sent no orders. The Buy-only research setup used the prior checkpoint's two-ETH maker cap, unchanged one-ETH hedge slices, source spread thresholds and documented quantity precision. The 20 ms primary completed one slice and stopped with one ETH and 0.000003 BTC after the strategy's spread guard. Both 10 ms and 40 ms sensitivity cases sold both ETH slices but retained BTC below Binance's 0.00001 BTC quantity step. Fees are a separately funded 0.075% DAI-equivalent model. The 40 ms case gained 3.96519235455 DAI after modeled fees and retained 0.000005 BTC marked at 0.10293015 DAI. No case was fully flat.

Public depth supports the modeled later executions at their causal arrival clocks. The strategy stays pending because every case retained assets, and the modeled executions have no author-account ownership evidence.

## Reproduce

1. Download the public first-of-month book and trade files using the two fetch scripts. The reference input manifests record the historical archive hashes.
2. Run the market screen and the staging script. Pass the pinned source Markdown to staging if it lives outside the default prior checkpoint.
3. Run replay_1204_dai.cjs twice with the established no-network runner. Name the outputs hedged1204.json.gz and hedged-repeat1204.json.gz.
4. Run independent_1204_dai.py, then verify_1204_fee_inventory.cjs with the pinned Markdown and output fee-inventory1204.json. Run build_1204_report.py.

The report contains the verified orders, fees, ending balances and source references. Raw archive payloads stay local.

