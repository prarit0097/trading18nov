# ZigZag archived quote capacity

The unchanged trigger formula was screened on complete Binance daily bars in four week and availability variants. The November 2023 start and January 2024 exit share the same eligible levels across these variants. The legacy variants are retained as diagnostics because they can incorporate an unfinished week. [FMZ source](https://www.fmz.com/strategy/430572) · [Legacy Pine weekly merge](https://www.tradingview.com/pine-script-docs/v3/essential/context-switching-the-security-function/)

The exchange archive shows the first January stop touch at 40,332.90 USDT. The last causal best bid at the 40 ms modeled execution cutoff showed 0.391 BTC. The modeled order would be larger, and the archive does not show executable size beyond the best bid. The coverage stays pending. [Official Binance public archive](https://github.com/binance/binance-public-data)

Copy both protocol files into a writable scratch directory. Run `python -B screen2954.py SCRATCH`, `python -B fetch2954_native.py SCRATCH`, then `python -B match2954_native_quotes.py SCRATCH`. The reports include archive hashes. Keep the raw trade and quote archives in scratch.
