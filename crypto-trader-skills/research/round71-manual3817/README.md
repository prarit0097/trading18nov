# FMZ #3817 manual hedge execution check

The pinned application displays bid/ask differences and routes paired openings and closing orders through explicit operator buttons. Its automatic position maintenance can reduce an existing imbalance. The original publisher demonstrated both manual button actions on simulated BTC futures and spot. [Source history, publisher demo and offline receipts](../fmz-native-round71-3817-manual-hedge.json)

Save the report's pinned Markdown as `pinned.md` and copy `verify3817.cjs` and a local Node executable named `node.exe` into an isolated scratch directory. Run the [offline AppContainer runner](../round69-bybit1101/sandbox.ps1) with that directory as `-Root`, `verify3817.cjs` as `-Script` and a receipt filename as `-Argument`. The verifier checks the source hashes and six independent command and inventory controls. Stub adapters record the source's requests without modeling fills or P&L.
