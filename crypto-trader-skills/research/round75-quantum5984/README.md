# Hummingbot #5984 Quantum Grid Allocator

The allocator selects a buy grid for an underweight ETH market under its 50% allocation option. The published source defaults to SOL. The replay uses official one-second candles and the archived Binance ETH quote and trade inputs used by the original GridExecutor host. The dependency version triggers a KeyError in the unmodified setup. A width-column alias leaves the data and trade rules intact. [Pinned controller](https://github.com/hummingbot/hummingbot/blob/3351adad0a09f6a57a202219d3e52fe794672421/controllers/generic/quantum_grid_allocator.py) · [Case report](../nonpine-round75-hummingbot-quantum-grid-5984.json)

Stage the original [Round 69 grid inputs](../round69-grid5978/README.md) in a market folder. Download the pinned controller as `quantum.py`, the pinned `TrackedOrder` module as `tracked_executor.py`, and the two one-second market archives with their `.CHECKSUM` files in a scratch folder. The case report links their sources. Use Python 3.13, pandas 3.1.2, pandas-ta 0.4.71b0 and Pydantic 2.12.5.

Run `python verify_quantum5984.py --base <grid5978-verifier> --market <market-folder> --inputs <scratch-folder> --output <scratch-folder>/receipt5984.json`. Repeat with `repeat5984.json`, then run `python report_quantum5984.py <scratch-folder> <output.json>` to verify the ledgers and regenerate the report.
