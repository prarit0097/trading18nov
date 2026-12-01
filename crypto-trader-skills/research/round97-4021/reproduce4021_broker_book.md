# FMZ #4021 dated gas-roll and Binance book verification

The sources are the published Pine v2 strategy, FXCM's two contemporaneous client notices, EIA first- and second-month NYMEX rates, the already staged public gas proxy, and Binance's checksum-verified crypto files.

Run from this directory with Python 3.11+, BeautifulSoup and IANA time-zone data. The first two commands make read-only public requests. The Binance download uses about 560 MB of local scratch space. Use the already verified Round 94/ng4021 inputs in the original relative folder, including its two downloaded gas CSVs, signed venue funding and marks, original strategy source and verifier.

    python fetch4021_broker.py
    python fetch4021_books.py
    python verify4021_broker_book.py optimized4021.json

The tool and JSON disclose the candidate broker reference-month expiries and the surrounding contract-relative price discrepancy. They retain every fixed execution witness, platform sample probe response status and exact file checksum. The modeled gross, costs, funding and drawdown are limited to complete supported quote-backed reversals in the preselected NG proxy timing case. The authored feed and historical hosted ledger remain unavailable.

