# FMZ #5092 trade history length diagnostic

The unchanged port uses the configured spot adapter and its published defaults. This separately scoped replay uses July 1, 2026 OKX BTC/USDT order books and trades for the first 12 minutes. The official issuer book archive supplies the three levels required by the program. The retained spot archive contains 4,157 consecutive trade IDs through the test, including all 500 prints needed before the earliest delayed startup read. The position fixture starts with one BTC and 58,628.05 USDT.

Using the public exchange default 100-trade list, the exact source completes 70 polls and the final in-window balance check with no order. The same code and market inputs generate a buy intent in 650 of the 1,500 chronological list-size and delay tests. The first occurs at 280 to 287 returned trades, depending on the modeled print delay. The requested limit was 58,646.8482 USDT against a 58,660.0 USDT best ask. The book snapshots and issuer prints during the next 600 ms remain above that buy limit. Actual order acknowledgement, fill, retry and settlement are unresolved. [Scope and evidence](round134-5092-trade-window-boundary.json) · [FMZ trade API](https://www.fmz.com/syntax-guide/fun/market/exchange.gettrades) · [OKX trade API](https://www.okx.com/docs-v5/en/#order-book-trading-market-data-get-trades)

The public host documents chronological response order and says list length depends on the exchange. It does not identify the historical FMZ connector count used here. The seeded BTC in the conditional no-order run changes value. The source bid-mark drawdown and terminal inventory mark are recorded separately in the source outcome. No strategy win rate or P&L row is added.

Copy the scripts and public-index.json to scratch. Obtain the pinned original Markdown and the FMZ numeric bundle from their prior references. The collector extracts a bounded three-level book window and saves the issuer trade ZIP. Keep both raw inputs and the derived quote/trade data in scratch.

    python -B stage.py SCRATCH
    python -B normalize.py SCRATCH
    node replay.cjs SCRATCH PINNED_5092_MARKDOWN PINNED_FMZ_HOST_JS

Use the staged [market input metadata](public-index.json) and [recorded hashes](capture-receipts.json) to check the archive before replay. [Pinned original port inputs](../round79-okcoin5092/README.md) · [Pinned FMZ host reference](../round133-turtle4855/round133-4855-daily-btc-zero-orders.json)
