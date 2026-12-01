# Hummingbot perpetual market making #5996 reproduction

The scored scope is one historical Binance USD-M ETH-USDT cycle that opened at 02:06:59.251918 UTC on November 1, 2026, and settled at 02:07:00.250000 UTC. The replay starts flat at 00:00:11 UTC on the same day and stops at the first fully closed cycle with no active orders. The alternate uses 0.10% bids and 0.20% asks, configured before running the replay. The original 1 ETH order amount, 5× leverage, one-way mode, 60-second refresh and zero spread take-profit and stop trigger are preserved. The strategy configuration permits both wider and narrower spreads, while its published required spread inputs have no production defaults.

## Inputs

Keep `round79/pmm5996` beside the existing `round66/pmm5996` scratch directory. The latter provides the previously pinned exact Hummingbot AST host, source, exchange rule snapshot and November 1 normalized quote, signed trade and funding files. The report records the corresponding public links and SHA-256 values. Download `binance-eth-native-126.jsonl.gz` and `binance-eth-native-127.jsonl.gz` using their URLs in the report with the `Accept-Encoding: gzip` header. Both persist the original compressed Binance WebSocket frames through the public Tardis historical capture.

Use Python 3.13 and PyYAML 6.0.3. The replay and verification run offline and never access or change an exchange account.

```powershell
py -3.13 replay5996.py
py -3.13 replay5996.py exact-action5996-repeat.json
py -3.13 verify5996.py
```

Both replay receipts must match. The verification binds every one of the 13 entry fills to a native WebSocket trade message and the official Binance daily archive, confirms price and trade capacity, and cross-checks the marketable take-profit against the most recent native best bid before its modeled arrival. It also confirms no funding boundary lies within the held interval and that both sides are flat after the native closure. The fill timer uses a one-second decision step and a fixed 250 ms simulated submission/cancellation acknowledgment.

The alternate cohort won before fees and lost after fees. The workbook drawdown is **1.458169 USDT** on the one-trade realized series. The detailed report separately records **1.548124 USDT** for its observed one-second mark-to-liquidation series. Scope remains one historical simulation with assumed regular-user fees and model order admission. The prior original-width shadow had no executable exchange-price interaction across the original day, so its result remains unmeasured.
