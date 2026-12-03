# Out-of-sample availability for the frozen residual strategy

**None of 75 newly registered UTC dates supplied the eight required Delta India testnet streams.** All 5,400 scheduled clocks lacked the required price history. There were zero generated signals, zero modeled or exchange trades and zero unresolved entered trades. Net P&L, win probability and trade drawdown cannot be estimated from these windows. The two previously modeled March 19 wins remain the only two settlements in the original March study and this independent historical test combined. [Three-window results](residual_replication_results.json) · [Original March results](residual_newdays_readout.md)

| Pre-registered block | Enrolled dates | Scheduled clocks | Dates with all eight streams | Settled baskets |
| --- | ---: | ---: | ---: | ---: |
| November 1–30, 2025 | 30 | 2,160 | 0 | 0 |
| December 1–30, 2025 | 30 | 2,160 | 0 | 0 |
| January 16–30, 2026 | 15 | 1,080 | 0 | 0 |

Prior studies and warmups covered every June 16–30, July 16–30 and September 16–30 date. All UTC days in April through October were represented in at least one of the archived campaign datasets. The February dates with missing bars had already been requested during the original test. The account and registered forward-testing period from November 16 onward was also excluded. The remaining 75 dates were selected using calendar coverage before fetching prices. The enrollment identifies the prior dataset for each preferred date, every eligible replacement date and the hashes of the original signal, fees, risk engine and score calculation. The independence claim applies to the named Delta studies and exclusions. [Frozen date enrollment](residual_replication_enrollment.json)

Each block queried all four five-minute trade series and all four mark series, including a one-day warmup. No rows were present. Four independent same-endpoint checks returned HTTP 200 and successful JSON. The three earlier BTC check dates returned empty arrays. The March 19 positive control returned 288 in-range five-minute BTC candles. This distinguishes a missing historical sample from a transport failure. It leaves the performance on those earlier dates unknown. [Dated request evidence](residual_replication_endpoint_checks.json)

The runner calls the unchanged residual proposal, admission, risk and settlement logic. Its rule and dependencies matched the SHA-256 hashes in the original registration. The capture SHA-256 was `8de7a65a82fe7deb9befe80c5b711de41f603fb7804a74b06c7ea407c8744e68`. The local raw archive expands to 24 named empty series. The registration fingerprint is `4b8e6eddc24d7463e1c6ca4b9605fe963de98ec7a332b9cec9d6ae58d1bf7bcb`. Run the following from this directory on the project host to reproduce. [Replication runner](residual_replication.py)

```powershell
python -B residual_replication.py register
python -B residual_replication.py collect
python -B residual_replication.py score
```
