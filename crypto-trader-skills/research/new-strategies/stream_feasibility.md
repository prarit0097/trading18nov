# Did streaming quotes rescue a four-coin R6 decision?

**No registered trade became eligible.** The four-coin divergence rule produced zero signals at the 18 scheduled decisions on December 3, 2026. Seven decisions also had a simultaneous public Delta testnet order-book stream. Keeping each usable REST quote and replacing each failed leg with an already-received streaming quote recovered zero of 19 failed legs. [Decision results](stream_feasibility_results.json)

| UTC decision | Fresh, deep REST legs | Eligible streaming legs | Complete combined basket | Divergence signal |
|---|---:|---:|---|---|
| 03:10 | 0 | 0 | No | No |
| 03:15 | 2 | 0 | No | No |
| 03:20 | 1 | 0 | No | No |
| 03:25 | 2 | 0 | No | No |
| 03:30 | 1 | 0 | No | No |
| 03:35 | 2 | 0 | No | No |
| 03:40 | 1 | 0 | No | No |

At each original decision instant, the comparison uses the latest streaming snapshot already received for BTCUSD, ETHUSD, SOLUSD and XRPUSD. It requires a positive spread, at least three contracts on both sides, an ordered book, a local receipt since the scheduled clock, and a maximum three-second age. It also requires the exchange update, exchange publication, local receipt and decision timestamps to be ordered. An update in the same local millisecond as the decision would be ambiguous and ineligible. The first eleven scheduled decisions preceded the stream. They contribute to the signal count only. [Portable raw evidence](stream_feasibility_evidence.json.gz)

All 28 latest streaming books displayed enough size. Fifteen passed the three-second decision-age test with all three timestamps at or before the decision. On all 28, exchange publication time was **92.655–123.885 milliseconds later than local receipt time**. That discrepancy prevents verification of the required clock order. It does not by itself measure network latency. The opportunity count therefore stays zero under the frozen rule. There were no account fills or measured trading returns.

Run `python -B stream_feasibility.py` from this directory to replay the saved evidence and compare every result with the published JSON. The archive includes all 18 raw R6 decisions, contiguous native message slices bracketing the seven cutoffs, the observed socket controls, and the hash of the original capture prefix. The replay verifies the registered schedule, original market inputs and divergence rule separately from liquidity. [Replay](stream_feasibility.py)
