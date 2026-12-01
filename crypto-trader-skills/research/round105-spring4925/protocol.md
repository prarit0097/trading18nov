# Strategy 4925 spring 2022 replay design

Run March 1, April 1 and May 1, 2022 UTC. These are the three consecutive first-of-month sessions after the verified February run and before the already tested June session. Select the whole batch before retrieving the price data. Publish every session outcome, including an early capacity or quote stop.

Keep original pinned strategy bytes. Use the earlier BTC/ETH 40% targets, opening wallet marks of 4,150 BTC and 3,850 ETH in USDT terms, 2,000 USDT cash, 0.25 percentage-point deadband, 00:01 UTC start, two-second poll and 100 ms arrival. Apply the prior 15-second quote freshness cap, marketability and displayed capacity rule, timestamp ordering, historical static price and lot witnesses, and modeled 10 bp received-asset taker fees. Report each FIFO offset with residual inventory. Only a fully offset opening adjustment under verified venue constraints can be considered for scoring. No discretionary fills, exits or parameter changes.
