# Local FMZ host boundary for strategy 642

The archived author example names BCH/USDC spot with BCH/USD weekly futures. The unchanged executable code requests CoinMarketCap’s Tether USD conversion and carries no BCH_USDC entry in its minimum and repricing maps. The two dated FMZ local engines return a fixed non-JSON response from the external query helper. Under the exact extracted functions, the strategy stops before its first market call. This reproduces the historical local host failure path. The production host and account settlement remain pending.

Run verify_legacy642.cjs from a scratch directory with the pinned strategy, the December 2019 author's page and the exact two dated public FMZ engine bundles named in the JSON report. The verifier pins the source and checks the source and host functions in a Node context without network access. [FMZ evidence archive](./round109-642-native-host-boundary.json)
