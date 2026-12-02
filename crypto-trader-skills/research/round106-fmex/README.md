# FMEX market archive and one-poll source diagnostics

CoinGecko’s 2019 FMEX integration preserves five original venue responses including a BTCUSD_P book with 150 price levels per side. The book originated at 07:47:27.920 UTC on November 30, 2019. The independently queried ticker shows 7,750, and the 8-hour funding index shows −0.0055% for the upcoming 12:00 UTC event. The captured estimated funding index was +0.0059%. No account-level funding or reward record accompanies these snapshots. [Original cassettes](https://github.com/coingecko/cryptoexchange/tree/24ebe3d290b6083da481911282f3cfb11b78d5de/spec/cassettes/vcr_cassettes/Fmex)

The archive predates the 2020 creditor programme. Strategies 10 and 11 pause at their published 9,000 lower bound. The legacy 358 source requests 10 contracts on each side at the ticker bid and ask. The pinned 358 script still stops at the missing `calcDepth` helper. The legacy 359 source requests 10 contracts at 7,750 bid and 7,751 ask. The pinned 359 script stalls before requesting an order at its default size of 10. At the separately labeled size of 100 it requests 101 contracts from the genuine book. All four IDs remain pending. The archive needs sequence-contiguous market data and linked order, fee, funding, and reward records for a performance result.

## Reproduce

Run these commands in a dedicated scratch directory with Python, PyYAML and Node.js. Set the launcher path to the existing network-isolated AppContainer script under `research/round69-bybit1101/sandbox.ps1`. Staging reads public source files and cassettes from pinned commits and checks their hashes.

~~~powershell
python stage_fmex_archive.py
python check_fmz_forks.py
Copy-Item -LiteralPath (Get-Command node).Path -Destination node.exe
& $launcher -Root (Get-Location).Path -Script verify_fmex_archive_runtime.cjs -TimeoutSeconds 25
python seal_fmex_archive.py
~~~

The sealer independently checks the legacy rank choices and recomputes the modified-size allocation with exact rational arithmetic. The JSON report lists sources, file hashes and details that affect interpretation.
