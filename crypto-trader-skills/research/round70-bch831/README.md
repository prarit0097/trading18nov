# FMZ #831 BCH-quoted data access review

The public Kaiko reference catalogue confirms CoinEx ETH/BCH trade coverage. The authenticated trade APIs and missing matching book prevent a scored strategy replay. The linked report distinguishes market identifiers, coverage dates, control queries and unknowns. [Archive access report](../fmz-round70-831-bch-archive-report.json)

Copy `inspect_bch831.py` and the report into a scratch directory. With Python and Requests available, run `python inspect_bch831.py --capture` to regenerate the 33 public checks and compare with the sealed result. Public endpoints and response keys can change. `--capture --build` records a fresh snapshot if a response has changed.
