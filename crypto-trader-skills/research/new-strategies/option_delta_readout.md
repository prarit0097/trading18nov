# Delta execution coverage for the ten-month options census

**None of the 10 directional signals could be priced on Delta India testnet.** The external rule selected 10 out of 7,296 scheduled hours from January through October 2026, five long and five short. All signals fell on three dates. Delta's public archive returned empty successful responses for the traded and mark one-minute series of BTCUSD, ETHUSD, SOLUSD and XRPUSD on every one of those dates. The missing prior-minute prices prevented planning, margin checks and admission. No order, realized P&L, measured win rate or drawdown resulted. [External signal register](option_census_signals.json) · [All execution outcomes](option_delta_results.json) · [Official testnet endpoint](https://docs.delta.exchange/#historical-ohlc-candles-sparklines)

| UTC date | Long | Short | Successful daily one-minute requests | Four-coin entry or mark endpoint |
|---|---:|---:|---:|---|
| February 5 | 3 | 2 | 8, all empty | Unobservable |
| February 6 | 2 | 2 | 8, all empty | Unobservable |
| March 8 | 0 | 1 | 8, all empty | Unobservable |

The original active-minute model and separate three-contract volume model tracked candidate, reversed and always-long portfolios independently for every calendar month. All six versions stopped at missing inputs at each signal. The matched controls therefore have no priced comparison. The original 5.9 bp fee and 3 bp execution allowance per side, 1.5× stress and account limits remain part of the frozen test; there was no quoted entry value on which to apply them. The eight months with no signal and the missing Delta prices in February and March have different causes. [Registration](option_delta_protocol.md) · [Offline replay](option_delta_replay.py)

**Coverage cross-check.** Repeating the BTC one-minute requests in ten narrow signal windows also returned zero candles. All 24 five-minute day/series queries and 20 supported BTC/ETH five-second signal queries returned zero candles. The same one-minute endpoint returned 60 consecutive BTC traded candles for the November 18 positive control. This verifies what the historical requests returned. It cannot establish that nobody traded on those dates. [Original Delta response bytes](option_delta_raw.json.gz) · [Request details](option_delta_evidence.json.gz) · [Independent gap responses](option_delta_gap_receipts.json.gz)

Run `python -B option_delta_verify.py` from this folder for the portable verification. It checks the signal-register hash, daily query grid, original public responses, narrow requests and independent accounts. [Verifier](option_delta_verify.py)
