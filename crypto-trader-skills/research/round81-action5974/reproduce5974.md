# Hummingbot Full Trading Example #5974 reproduction

The pinned native backtester has a disconnected controller action queue. The pinned live controller host has a separate queue consumer. The isolated historical replay loads the unchanged example through that public host path and runs the native PositionExecutor branches with public market data and an offline transport.

The source example requests MARKET in its first scenario. The exact triple-barrier order builder keeps the default LIMIT and initializes the order price with BestBid. With the default 0.1 ETH amount this rests as a GTC order. On November 1, 2026, four official and raw Binance ETH-USDT perpetual print witnesses support its modeled maker fill at 2,253.90. The source 300-second clock produces a market sell at the archived 2,254.17 bid. The controller's exposed runtime interval is set to 360 seconds in this isolated test, while the native executor clock stays at one second. The original one-second host plans additional maker and chaser orders. Those intents are documented separately and have no score. Position mode is ONEWAY and the modeled closing sell exactly offsets the only active long. No funding boundary is crossed.

## Inputs and verification

Keep `round81/action5974` beside `round71/statarb5985`, `round78/statarb5985`, `round78/pmm5982`, `round79/pmm5996`, and `round66/pmm5996`. The shared earlier scratch trees provide the pinned Hummingbot models, offline executor adapters, adjacent market admission rules and public November 1 market archives. The three exact action-queue source files and the public GitHub path-history JSON are in this scratch directory. The report lists stable source links and market input hashes. Retrieve the raw ETH book and trade gzip files using the report's first and sixth minute sample URLs with the `Accept-Encoding: gzip` header.

Use Python 3.13, pandas 2.2.3, Pydantic 2.12.5, and scikit-learn 1.7.0. Run the replay twice, with execution isolated from network or an exchange account.

```powershell
py -3.13 replay5974.py
py -3.13 replay5974.py queue-action5974-repeat.json
py -3.13 verify5974.py
```

The verifier checks byte-identical repeats, native order receipts at the modeled 250 ms acknowledgment, four signed trades against the official Binance archive and raw capture, the latest received BBO frames, and the fee and funding arithmetic. Net loss was **0.1307865 USDT** for this one closed position, with no residual order, position, or queued action. The detailed one-second marked drawdown was **0.20375 USDT**. This score is limited to the isolated initial path. The original pinned backtester and complete default one-second trading session remain unscored.
