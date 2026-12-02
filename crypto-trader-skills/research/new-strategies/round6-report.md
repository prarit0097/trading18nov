# Binance positioning signals on Delta four-coin baskets

**None of the three candidates qualified.** Large-trader divergence produced positive base net P&L in July and August, but the July margin was four cents across 13 baskets and disappeared under higher costs. In September all 216 proposals across the three rules exceeded the four-coin margin budget. The final block supplies evidence about account feasibility, with no settled trades on which to estimate win rate.

These are simulations of BTC, ETH, SOL and XRP traded together on Delta India testnet. Each settled basket counts once. The earlier real demo ledger and the historical catalogue served as design evidence. No new account order or ledger entry was made. [Registered rules and evaluation criteria](round6-protocol.md)

| UTC dates in 2026 | Rule | Signals | Settled baskets | Wins | Entry dates | Gross USD | Base net USD | Stressed net USD | Unresolved entries / exits |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| July 16–30 | Position build | 13 | 9 | 0 | 4 | −5.2215 | −13.0395 | −16.9485 | 2 / 0 |
| July 16–30 | Large-trader divergence | 29 | 13 | 4 | 6 | +11.1996 | +0.0410 | −5.5383 | 6 / 1 |
| July 16–30 | Deleveraging reversal | 12 | 2 | 2 | 2 | +2.7285 | +1.0287 | +0.1788 | 2 / 1 |
| August 16–30 | Position build | 69 | 3 | 1 | 2 | −1.1892 | −3.8589 | −5.1937 | 0 / 0 |
| August 16–30 | Large-trader divergence | 237 | 7 | 3 | 2 | +11.8218 | +5.3483 | +2.1115 | 0 / 1 |
| August 16–30 | Deleveraging reversal | 52 | 1 | 0 | 1 | −5.1696 | −6.0970 | −6.5607 | 0 / 0 |
| September 16–30 | Position build | 47 | 0 | — | 0 | — | — | — | 0 / 0 |
| September 16–30 | Large-trader divergence | 148 | 0 | — | 0 | — | — | — | 0 / 0 |
| September 16–30 | Deleveraging reversal | 21 | 0 | — | 0 | — | — | — | 0 / 0 |

**Economic interpretation.** July large-trader divergence earned $11.1996 gross and paid $7.3973 in modeled commissions and $3.7613 in execution drag. August's $5.3483 base gain occurred across only two entry dates. Its adjusted lower day-bootstrap mean was −$0.7541 per basket. One unresolved exit suspended the August account, so the observed trades leave substantial selection uncertainty. July deleveraging reversal's two winners cannot establish repeatability, and its sole settled August basket lost $6.0970. Position build lost money in both periods that had fills.

**Why the final period generated no trades.** The illustrative account allowed 80% of $136.80, or $109.44, for margin. Across every September proposal, the four required three-contract notionals divided by five summed to $119.21–$150.17. This already exceeds the allocation before adding fee reserves or padded planning prices. Increasing capital, changing leverage or reducing contract sizes would constitute a different experiment.

## Evidence, coverage and reproducibility

The two workbook checks used the pooled 30-minute records for IDs #1829, #3874 and #4885 and independently summed all 209 demo closes, commissions and gross-winner-to-net-loser conversions. These earlier outcomes motivated the 30-minute external features and the cost hurdle. None of those catalogue systems was copied or ranked as a Delta trade recommendation.

All 204 requested Binance public files passed the publisher's SHA-256 sidecar checks. They comprise 12 monthly five-minute USD-M kline files and 192 daily metrics files for four instruments, including warm-up. The four-symbol Delta tape hash is `155fa02c4fe6f3f26fcab1d14a21a733c3834da25cc1928481cc70142dd0b235`. Of 3,240 scheduled, funding-eligible portfolio decisions in each block, 2,040 July, 2,559 August and 2,627 September decisions had an active preceding Delta trade on every coin and complete histories. Missing Delta histories excluded 113, 61 and 57 decisions respectively. Inactive last bars accounted for the remaining exclusions. Every scheduled decision had complete external feature timestamps. Binance historical metrics have no contemporaneous local receipt timestamps. The replay leaves five minutes after the last kline closes as an assumed availability margin. Candle opens cannot establish synchronized executable size on Delta. [Source URLs and hashes](round6-manifest.json) · [Delta candle capture](round6-delta.json.gz)

The frozen rule hash before inspecting these evaluation windows was `b869ebc48f133c44e87e1d2b88ca8a8ec2d568c669374b02a0b6ad06d4e1bf3d`. Synthetic checks covered directional signs, declining versus rising open interest, and a peer timestamp mismatch. An independent decimal replay verified all 35 complete baskets and 140 legs against the underlying bars, including signed quantities, rounded stops and targets, adverse-first exits, commissions, execution drag, stress and maximum settled-equity drawdown. A separate calculation reproduced the binding September margin floor for every proposal. August dates overlap earlier BTC/ETH work and September partly overlaps the prior catalogue windows. The project cannot claim that those markets and dates were previously untouched. [Complete results](round6-results.json) · [Independent checks](round6_verify.py)

To reproduce from this directory, point the cache argument at a writable directory with space for the public archives. The checked-in Delta capture may be copied into that cache before collection. The four commands below register no orders.

```powershell
python -B round6_rules.py
python -B round6_inputs.py F:/codex-temp/round6-public
python -B round6_replay.py F:/codex-temp/round6-public F:/codex-temp/round6-recheck.json
python -B round6_verify.py F:/codex-temp/round6-public F:/codex-temp/round6-recheck.json
```
