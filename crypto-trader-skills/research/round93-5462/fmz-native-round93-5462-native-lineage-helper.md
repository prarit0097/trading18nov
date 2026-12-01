# FMZ #5462 July source and order identifier dependency

The archived publisher page confirms both source revisions for FMZ strategy 345080. The May 20, 2022 capture matches the February executable used for the earlier offline BTC and ETH results. Six later captures through January 2025 match the July executable byte for byte. Two further captures preserve the same executable text once presentation changes and the attribution line are accounted for. [May 2022 publisher capture](https://web.archive.org/web/20220520201058id_/https://www.fmz.com/strategy/345080) · [September 2022 publisher capture](https://web.archive.org/web/20220925110612id_/https://www.fmz.com/strategy/345080)

The exact July buy, buy-close, sell and sell-close wrappers each call lowercase uuid with argument 16 while constructing the client order ID. Every archived July body lacks a declaration for that name. Seven captures of linked companion publications, including three with the same source author header, supplied no attributable declaration. FMZ documents its uppercase UUID function as a no-argument, live-only API returning 32 uppercase hexadecimal characters. [Official FMZ UUID reference](https://www.fmz.com/syntax-guide/fun/global/uuid) · [Archived companion strategy](https://web.archive.org/web/20220520193248id_/https://www.fmz.com/strategy/348791)

An offline check exercised all four archived July wrappers on BTCUSDT and ETHUSDT, with and without an inert uppercase control binding. All 16 cases raised the same missing lowercase identifier before reaching the mock exchange transport. The uppercase control was never invoked. This independently confirms the first-order blocker already observed in market-data replay.

A separate February 25, 2022 reader report mentions an error converting GET to an integer in main. Its reported location is adjacent to the archived early source's Binance hedge-mode query. The comment does not identify the exact execution environment, so it remains an earlier user report. [Publisher snapshot preserving the comment](https://web.archive.org/web/20250426074842id_/https://www.fmz.com/strategy/345080)

The July entry remains pending for its exact original helper or a source-linked deployment template. The February replay evidence retains its earlier attribution. There are no July win-rate, P&L or drawdown rows.

## Reproduce

Use Python with Requests and Beautiful Soup and a Node.js interpreter. Run the stage, wrapper check and verifier in the same directory. The stage can reuse existing public archive captures.

1. `python stage_5462_r93.py`
2. `node check_wrapper_binding_5462_r93.cjs`
3. `python verify_5462_r93.py`
