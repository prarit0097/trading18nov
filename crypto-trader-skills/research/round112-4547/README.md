# Ghost Trend June AXS book replay

The unchanged source's 51-market selector chooses AXSUSDT. A modeled buy of 20 AXS at 23.86 and subsequent same-symbol sell-to-close at 22.99 both fit the visible native quote quantity. A 15-second scanner delay and 40-millisecond route delay are explicit assumptions. The modeled long closes before the next funding event. The separate reversal short and whole-portfolio execution remain out of scope.

At the dated regular 0.04% taker rate per side, gross is −17.40 USDT, modeled commissions are 0.3748 USDT and net is −17.7748 USDT. The sampled mark-to-market drawdown is 22.6909094 USDT. Both calculations agree when the close of the entry minute is included. Bracketing 2022 exchange rule snapshots agree on a 1 AXS market quantity step. The model uses historical book and mark observations. Original order acceptance, account fee tier and execution timing remain unverified. The report adds no scored BTC or ETH row.

## Reproduce

Use the Round 75 source and candle folder described in ../round75-ghost4547/README.md. Place both current replay scripts in scratch. Run june1_exact_selector4547.py, then verify_ghost4547_native_book.py, using --repo for the crypto-trader-skills checkout and --research-root for scratch. The data URLs and hashes are recorded in the replay report. Keep raw compressed market data local. To reproduce the independent check from the replay report, run verify_4547_issuer_math.py with --report, --scratch, --out and --fetch. It downloads the two archived rule responses and signed venue mark and funding files.

The separate June 14 BTC/ETH L2 provider responses verify file catalogue coverage and June 14 availability. Access to actual payloads requires purchase for that date. No purchase or subscription was made. [Binance public archives](https://github.com/binance/binance-public-data) · [Tardis Binance Futures data](https://docs.tardis.dev/historical-data-details/binance-futures)
