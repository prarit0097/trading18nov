# FMZ #39 in the October 2025 Bybit and Gate cascade window

The published code completed all 1,920 half-second decisions from 21:14 through 21:29:59.500 UTC on October 10, 2025. This configuration uses Bybit ETH/BTC as the direct market and Gate ETH/USDT and BTC/USDT as the two hedge markets. The issuer archives provide venue publication clocks. The exact-source replay returns the most recent quote at each modeled dispatch clock. All three quote requests precede the waits. Initial fixture balances leave both order branches eligible on their balance checks. The largest observed spread was about 0.00063508 BTC per ETH, below the authored 0.0007 trigger. The order count is zero and the win rate is undefined. [Published strategy](https://www.fmz.com/strategy/144257) · [Gate historical format](https://www.gate.com/help/annlist/others/21688/Gate.io-Makes-all-Historical-Data-Downloads-Available-Transactions-Depth-Contract-Snapshots-for-Quantitative-Backtesting) · [Bybit order book fields](https://bybit-exchange.github.io/docs/v5/websocket/public/orderbook)

A separate test permits each quote to vary independently over the next 250 ms after dispatch. Its conservative upper bound stays beneath the trigger at every decision. The tested historical window has zero realized P&L, fees, and realized drawdown. The prefunded holdings alone would have had 10,641.31 USDT of peak-to-trough marked drawdown, or 8.51 percent of their peak value. The report records that separately from strategy cash flows. The synthetic lifecycle verifier covers both order directions and unsuccessful legs. No execution outcome or original deployment is measured by this window. [Clock envelope](round131-39-gate-bybit-250ms-envelope.json) · [Original lifecycle verifier](../round81-triangle39/verify_39_lifecycle.cjs)

Copy the scripts into a scratch directory and place the pinned FMZ 39.md there. The original source and historical quote archives stay in scratch. The two Gate orderbooks_slice downloads provide the primary observations. The separate Gate delta reconstruction runs as a diagnostic because its cross-check against the published snapshots shows some price mismatches.

    python -B capture_gate_windows.py
    python -B capture_bybit_window.py
    python -B verify_issuer_triangle.py
    node run_39_exact.cjs 39.md round131-39-gate-bybit-ticks.json round131-39-exact-source.json

The staged quote table must hash to the value in the [exact source result](round131-39-exact-source.json). The workbook row and scope are in the [coverage report](round131-39-coverage.json).
