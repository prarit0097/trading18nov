# Strategy 4925 July to November 2022 replay design

Use all remaining untested 2022 month-start UTC sessions, July 1 through November 1, as a fixed five-day batch. Each session starts independently. Finish the calendar of prior research without selecting days for returns. Retain all outcomes, including a session halted by quote or fill constraints.

Use the pinned source, 40% BTC and 40% ETH targets, portfolio opening marks of 4,150 and 3,850 USDT respectively, 2,000 USDT cash, a 0.25 percentage-point deadband, 00:01 UTC start, a two-second poll and 100 ms modeled arrival. Keep the prior 15-second observation-age cap, spot order rules and displayed best price and size checks. Use the 0.1% regular-user undiscounted taker-fee model for ETHUSDT in each session and for BTCUSDT on July 1. Use the dated BTCUSDT zero-fee promotion for August through November. Fees apply in the asset received.

Verify every emitted order, costs, FIFO matches and marked drawdown independently. A fully offset opening position is eligible for further qualification only if the remaining exchange rules and market facts check out. Unsupported fills stop the replay. No manual close, trade-direction override or threshold tuning. [Binance fee announcement](https://www.binance.com/en/support/announcement/detail/10435147c55d4a40b64fcbf43cb46329)
