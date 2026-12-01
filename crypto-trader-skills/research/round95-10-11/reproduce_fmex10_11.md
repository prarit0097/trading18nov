# FMZ #10 and #11 FMEX BTC order and settlement evidence

The short and long publications are separate. Both describe a manual BTCUSD_P opening position of 1–1000 USD face before near-book quoting. They cancel all orders at the start of each loop and when stopped. Neither source closes every position on shutdown, reads its own declared fill history, or posts mining credits to a ledger. The strategy's separate position-cap cleanup remains active after an out-of-range price wait. [Short publication](https://www.fmz.com/strategy/178417) · [Long publication](https://www.fmz.com/strategy/178347).

An archived March 2020 copy of FMEX's documentation establishes ticker field meaning and the authenticated order, fill, position, turnover and fee routes. FMEX limited its public endpoints to recent data and directed historical requests to support. Its 2019 illustrative matched order shows a negative maker fee equivalent to 0.025% in BTC on a one-dollar face inverse contract. This confirms the example's accounting. Rates, fees and settlement for either strategy remain unavailable. [Archived official docs](https://web.archive.org/web/20200311155348id_/https://developer.fmex.com/zh.html).

Eleven public production BTCUSD_P snapshots survived in three separate clips published September 30, 2020. Eight intra-clip rolling-volume changes reconcile contract quantity to BTC to less than 8×10⁻¹² BTC. One two-contract change paired with a one-contract last trade establishes incomplete trade coverage. None of the 11 displayed last prices touches a posted price in the corresponding replay clip.

Both byte-pinned JavaScript sources were run in a network-isolated AppContainer. With a documented-range directional 100-contract position fixture, the short source submits 80, 50 and 16 post-only limit intents. The corresponding long counts are 83, 40 and 17. Flat controls still produce imbalance orders, with short counts 30, 0 and 6, and long counts 43, 0 and 9. Model state has no fills, fees or outcome. Historical timestamps, startup basis, accepted orders, executions, cutoff inventory and same-account creditor unlock records are still necessary for performance scoring. [Production ticker sample](https://cppalliance.org/newsmedia/news/richards-september-update/) · [Creditor release guide](https://www.fmz.com/digest-topic/5834).

## Reproduce

Keep the exact 10.md and 11.md pinned GitHub documents in this directory. Stage the March 2020 official API archive as official-fmex-doc-2020.html. The earlier Round70 FMEX scratch holds the public C++ Alliance capture, independent mirror, offline AppContainer runner and portable node.exe. Copy the Node executable into this separate scratch directory. The scripts do not access trading accounts or send exchange order requests.

    python stage_fmex10_11.py
    python probe_fmex10_11.py
    & ../../round70/fmex358/sandbox.ps1 -Root (Get-Location).Path -Script replay_fmex10_11.cjs -TimeoutSeconds 40
    python -X utf8 -B verify_fmex10_11.py
    python -B audit_fmex10_11.py

Public probe transport outcomes can vary. The replay and archived API documentation use checked stable files. The sealed report SHA256 is 6222d3ad6e9a25f1b460a9d4590dbc1443f8fbf3d99fda08d6c719e48f183447.
