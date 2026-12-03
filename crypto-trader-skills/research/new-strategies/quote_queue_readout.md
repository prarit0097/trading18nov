# Could a short wait yield a tradable four-coin basket?

In the December 3 05:35 UTC development recording the fixed four-coin quote failed on ETH. Waiting for the **first** second with four acceptable quotes found all four at 05:35:32. One second later the attempted marketable entry no longer had four eligible books. The four quotes at the exact 05:45:33 deadline were eligible. The persistent imbalance signal also lacked a usable prior four-coin snapshot. No executable quote pair, fees-adjusted P&L or order resulted. The selection at :32 used only data available by then. For this recording the originally registered :30 failure was already known when designing this queue.

On December 3 the two new decision slots were registered at 06:05 and 06:20 UTC before capture. Each uses at most eleven one-second checks at +30 to +40 seconds, allowing one attempt at the second after the first acceptable decision. Hence the direction signal and the attempt at a price can fail separately. The original risk limits and three-second freshness threshold apply to every possible book consistent with the pre-decision clock readings. The fixed-clock comparison, including the 05:35 original, remains intact. A displayed price can disappear before a marketable order reaches the exchange.

The independent verifier rebuilt the timing interval from wire replies, selected all feasible snapshots, verified their depth and timestamps, recalculated direction and classified each endpoint. The public top-of-book feed reports best bid and ask. The exchange documents that unchanged quotes can have a five-second publication interval, which matters under the campaign's three-second threshold. [Delta feed specification](https://docs.delta.exchange/#ob_l1) · [Registered rule](quote_queue_protocol.md) · [Development result](quote_queue_1796276100_results.json) · [Independent verification](quote_queue_checks.py)

## Completed registered observations

| UTC clock | First eligible decision (seconds after slot) | Causal direction BTC/ETH/SOL/XRP | Attempt priced | Deadline priced | Candidate net USD | All-long control net USD |
| --- | ---: | --- | --- | --- | ---: | ---: |
| [05:35 development](quote_queue_1796276100_results.json) | 32 | No signal | No | Yes | Unavailable | Unavailable |
| [06:05 forward](quote_queue_1796277900_results.json) | 37 | No signal | Yes | Yes | Unavailable | -3.97736 |
| [06:20 forward](quote_queue_1796278800_results.json) | 32 | No signal | Yes | No | Unavailable | Unavailable |
