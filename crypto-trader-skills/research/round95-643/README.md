# FMZ #643 OKEx weekly rollover

The pinned July 2019 code configures BSV/USD inverse futures. Its loop requires at least 51 hourly candles for the current weekly, next weekly and quarterly contracts before reading positions or handling a leg left open at settlement. The original Botvstools ZIP and authored BTC/ETH settings remain unavailable. This round found no template payload at the public WordPress or Wayback paths. [FMZ publication](https://www.fmz.com/strategy/157635), [original template reference](https://www.pcclean.io/45gd).

The November 1, 2019 archive provides exact BSV, BTC and ETH dated futures. The old 191101 weekly trades cease near the 08:00 UTC scheduled expiry. The newly listed 191115 lanes deliver first recorded trade messages around 08:20:02 UTC. Only 16 hourly buckets exist for each of those contracts that day. A host that uses each dated contract's own candles cannot admit the 51st bar before November 3 10:00 UTC including the forming candle, or 11:00 UTC if it requires closed candles. The exact historical FMZ alias and backfill behavior remains unverified. [Contemporary OKEx announcement](https://www.okx.com/en-us/help/launch-of-futures-contract-daily-settlement-and-adjustments-of-perpetual-swap-settlement-and-funding-time), [OKEx futures archive](https://docs.tardis.dev/historical-data-details/okex-futures).

The unchanged source ran with real BSV quotes for 18,799 three-second checks. It received a favourable 51-row current-week illustration to isolate the new next-week barrier. It read zero positions and attempted zero helper orders. The unmatched 100 lots were a local position fixture. A separate 51-row readiness control reached the imbalance branch and passed observed quotes into its helper calls for 0, 0 and 100 lots. The helper returns were simulated. The workbook remains Pending with no scored trades or settled P&L.

## Reproduce

Place the pinned 643.md and prior archived Tardis catalogue snapshot tardis-catalog-archived.json next to these scripts. The report includes source and archive hashes. Keep large raw inputs and generated frames local.

~~~powershell
python download_643_rollover.py
python probe_template643_r95.py
python verify_643_rollover_market.py
node verify_643_rollover_runtime.cjs
python audit_643_rollover.py
~~~

Use the saved public template responses for byte-identical regeneration. A later search can produce different status codes from the archives. The independent auditor re-reads compressed trades and confirms the original readiness result and workbook status.
