# R6 London handoff and the causes of 36 earlier no-signal readings

**Pause checkpoint.** The owner paused before the next registered session. All observers and launchers stopped. London and New York times below describe the prior registration. [Campaign state](campaign-checkpoint.md)

At the December 3, 2026 check around 06:51 UTC, the first London clock that could legally submit under the registered demo study was **08:05 UTC / 13:35 IST** (epoch 1796285100). All entry transmissions must happen before **08:06 UTC / 13:36 IST**. The London public observer starts its decision grid at 07:55 UTC; 07:55 and 08:00 fail the funding-time rule. The first eligible New York clock is 14:25 UTC / 19:55 IST with a deadline of 14:26. London has 13 of 18 time-eligible clocks, New York has 14 of 18. Neither session had a receipt at this check. A valid direction and affordability at a future clock remain unknown. [Registered schedules and coordinator](positioning_session_handoff.md)

The original positioning observer and the separate London market recorder supervisor were running. Neither has an order route. The process inventory found no R6 private IOC controller and no Windows scheduled task whose action arguments named that controller, the registered observer or the passive pilot supervisor. Both legacy holds existed. Both study-specific holds were absent, as were their lifecycle and receipt databases. These are local observations as of the check. The scan cannot establish the absence of an externally named scheduler or current account eligibility. If the operator is absent when an otherwise qualifying one-minute window expires, the public observation still completes and the private experiment misses that opportunity. [Private controller](ioc_live_study.py) · [Read-only public handoff checker](positioning_session_handoff_check.py)

## Why the two earlier windows could not enroll

The frozen divergence rule first requires four-coin notional-weighted movement above 26.7 basis points, measured from the preceding nonoverlapping ten-minute intervals. It then requires the absolute difference between top-trader and crowd log-ratio changes to reach 0.001 on every coin and opposite movement of those two inputs on at least two coins. The resulting four directions come from the signed differences. The rates below use all public observations; some had separate funding, data or earliest-private-window exclusions. [Frozen rule](round6_rules.py)

| Original UTC observation window | Public observations | Movement threshold passed | Both divergence conditions passed before applying movement filter | Four contemporaneous fresh books | Original eligible signals |
|---|---:|---:|---:|---:|---:|
| Dec 2, 20:30–21:55 | 18 | 0 | 12 | 0 | 0 |
| Dec 3, 02:15–03:40 | 18 | 0 | 2 | 0 | 0 |

| Window | Coin books | Already over 3s when read | Crossed 3s waiting for other reads | Fresh at decision | Median callback-to-decision delay | Time from slot to decision, min–max |
|---|---:|---:|---:|---:|---:|---:|
| Dec 2 | 72 | 49 | 2 | 21 | 118ms | 3.32–10.49s |
| Dec 3 | 72 | 43 | 3 | 26 | 55ms | 3.68–9.61s |

Of 97 stale coin books, 92 were already stale at the local callback under the original host-clock policy. ETH was stale at decision at 35/36 clocks, including 34 already stale when received. These are original REST top-book last-update timestamps. Age can include exchange update cadence, network delay and clock offset. The evidence cannot allocate the 92 cases between these causes. No previously qualifying signal was lost to the absence of the private dispatcher in these windows.

## Admission and verification

The public receipt must preserve its original Binance source hashes, seven timestamp-aligned observations per coin, 24 completed Delta bars per coin with activity on the last bar, all four directions and usable original books. It must also pass the immutable source/receipt, revision and funding checks. Private admission requires a matching authenticated testnet account with linked daily postings, no foreign orders or positions, correct contract terms, fresh books and mark (at most 3 seconds old), at least three contracts on each requested side and a spread at most 30 bp. The frozen limit can cross at most 3 bp beyond the original quote, rounded inward. The mark must sit inside the bracket. Four positions of three contracts must fit 80% of available funds, with permitted configured leverage of 1×, 2× or 5×, $10 per leg and $30 daily including buffers. Earlier filled legs must have confirmed protection before sending the next. A missed, expired or stale receipt cannot be replaced by a later market snapshot. [Receipt checks](round6_enrollment.py) · [Price and risk planner](ioc_pilot.py) · [Order boundary](ioc_live_study.py)

The [portable archive](r6_handoff_readiness_source.json.gz) preserves the exact text of all 36 original public market receipts and the four original manifests. The [replay](r6_handoff_readiness.py) verifies their hashes and pinned source versions, reconstructs every Binance feature from the saved public rows, recomputes directions and classifies all 144 books. Run:

```text
python -B r6_handoff_readiness.py
```

Archive SHA-256 is `17aa7809e54024f1e1a412e83bb232295f4e0bcefbbad73977fd58089aed5462`. Individual receipt hashes and all calculated values appear in the [results](r6_handoff_readiness_results.json). Eight offline test modules passed **61/61** in the pinned public/private controller environment, covering both schedules, expiry, revised inputs, signed orders, partial fills, failed acknowledgements, portfolio risk, ownership and accounting. This audit made zero exchange calls or orders. No future clock was armed.
