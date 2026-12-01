# GCC FMZ #4925 Binance spot basket

The posted GCC v1.1 defaults allocate 20% each to BTC, ETH, BCH and LTC. USDT represents the other 20%. Its code enters the order branches at drift beyond one percentage point, requires minimum quantity and multiplies the proposed quantity by the existing position’s value in its secondary threshold. A cash-only fixture cannot pass that threshold. The source's static order precision dictionary lacks BCH even though contemporaneous Binance exchange metadata includes BCHUSDT. An actionable BCH branch raises a Python KeyError before submission. Round 63 showed both directions independently. The unchanged publisher code exits in FMZ's native backtest environment.

The author's public comment says the live grid displayed elsewhere used a different approach. The linked XMaxZone controller is separate. Its prose gives one percentage point and an XRP basket. Its implementation uses 1.5 percentage points and its default basket contains BCH. Its fresh-start Funding lookup subscripts an initial integer account state when the persisted value is absent. These sources leave the corrected GCC build, original wallet and original fills unverified. [GCC](https://www.fmz.com/strategy/329093), [XMaxZone](https://www.fmz.com/strategy/322357).

The Round 93 host runs the pinned GCC Python unchanged with a local account and archived Binance Spot best bid, ask and quantities reconstructed from public L2 updates on 2022-01-01 UTC. The 2021-11-21 v3 and 2022-01-24 v1 exchange-info archives agree on relevant price, lot and min-notional filters. The exact 2022-01-01 v1 response remains unavailable. Receipts are local modeled outcomes from visible capacity. Causal state is selected by quote receive timestamps. The 15-second quote age cap is a replay acceptance bound, and the archive only records book changes.

A cash-only wallet and a balanced hypothetical 10,000 USDT wallet each complete 8,201 two-second polls with zero orders. A separate branch witness moves 150 USDT of initial mark from ETH to LTC and retains the four default strategy allocations. At the first poll the source requests an ETH buy and LTC sell. In the 100 ms model, 0.0407 ETH at 3,684.84 and 1.025 LTC at 146.20 each fit displayed size. Modeled fees are 0.299827988 USDT equivalent. The 0 ms and 250 ms sensitivities each reproduce both order directions. The combined capacity uses the same poll clock for both sequential submissions. The replay stops at 04:34:22 UTC when the BCH observation is 15.886121 seconds old. The 0.86368% maximum sampled mid-mark drawdown in the 100 ms drift witness is an open-inventory diagnostic. A strategy-generated round trip and portfolio liquidation remain unverified.

The workbook companion retains Pending and omits scored rows. No real orders or account access occurred.

## Reproduce

Place the following files in one directory.

- 4925.md is the pinned GCC source with SHA-256 57d89c3870303002ea4a70f4af9ca251aaf28e15f0b88bf953da9da7b17b93ad.
- metadata.json is the Round 63 curated archive crosswalk. The original repo evidence is fmz-4925-archived-metadata-evidence.json.
- replay_gcc4925.py and verify_gcc4925_jan.py.

Download the four first-day quote archives through Tardis public routes and retain package checksums from the report. [Binance archive coverage](https://docs.tardis.dev/historical-data-details/binance), [quote event schema](https://docs.tardis.dev/downloadable-csv-files/data-types#quotes).

~~~powershell
foreach ($coin in 'BTC','ETH','BCH','LTC') {
    $name = "${coin}USDT.csv.gz"
    curl.exe -fLsS "https://datasets.tardis.dev/v1/binance/quotes/2022/01/01/$name" -o "jan-$name"
    if ($LASTEXITCODE -ne 0) { throw "Could not download $name" }
}
python replay_gcc4925.py
python verify_gcc4925_jan.py
~~~

The independent verifier reads the raw archives separately, reconstructs source order gates and quantities with decimal arithmetic, verifies displayed capacity, and ties modeled fees, wallet and drawdown to the companion.
