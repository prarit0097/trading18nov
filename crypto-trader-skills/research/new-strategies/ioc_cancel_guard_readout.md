# What happened after the first unfilled basket order?

**Once a three-contract entry IOC had completely cancelled, 41 later leg entries still filled across 18 of the 93 planned four-coin baskets.** Those 41 positions earned −$1.68150 before costs, incurred $2.25183594 in actual entry and exit commission and −$0.00562197 funding, and closed at **−$3.93895791**. Eight of the 41 positions won. All 18 baskets began with an unfilled order, so they had no earlier filled position that required closing.

The historical executor accepted each exchange response and persisted it before moving to the next slot. Both the saved three-contract code and the current code break on an unknown response. A terminal, completely unfilled response can continue the loop. A causal change worth testing is to cancel the rest of the *unsent local intents* after the first confirmed, fully unfilled IOC in a basket that requires all four coins. Any position already open would continue under its existing protection and timer. [Batch execution implementation](../../crypto_skills/delta_execution.py)

| Cohort of original attempts | Attempts | Actual active baskets | Actual winners | Actual net USD | Active with guard¹ | Winners with guard¹ | Net with guard¹ |
|---|---:|---:|---:|---:|---:|---:|---:|
| All | 93 | 65 | 14 | −23.90120 | 47 | 10 | −19.96224 |
| First 46 | 46 | 31 | 8 | −11.51094 | 21 | 5 | −9.86504 |
| Last 47 | 47 | 34 | 6 | −12.39026 | 26 | 5 | −10.09720 |
| Originally planned BTC/ETH/SOL/XRP | 80 | 56 | 12 | −22.66578 | 42 | 9 | −18.99399 |

¹ A mechanical same-fill subtraction. The comparison keeps all other historical executions, exchange charges and funding exactly as recorded. It does not respread capital, invent replacement fills or simulate changing subsequent balances or decisions. All data fall on one India trading day.

**What the guard changes.** Complete four-leg baskets stay at **34/93 attempts**. Partially filled baskets fall from 31 to 13. Active-basket win rates are 14/65 (21.5%) observed and 10/47 (21.3%) under this subtraction. Avoiding stranded sub-baskets reduced the historical dollar loss but supplies no directional advantage. A separate future reliability test could record how many intended four-coin baskets remain intact and how many unwanted positions are avoided. It should timestamp receipt of the cancellation on the same local clock as later dispatch. Current loss, margin and protection limits still apply.

**What was actually observable.** Of 372 staged intents, 131 had no exchange submission and 241 had terminal IOC orders. There were 209 fills and 32 fully cancelled three-contract IOCs, all with the venue's insufficient-orderbook-size reason. The first cancellation occurred in 28 attempts, 23 at slot one and five at slot four. In 20 attempts, the venue created another order after its first recorded cancellation. Of the 45 later orders, 41 filled and four also cancelled. All 34 complete baskets retained their four original entry fills. In the remaining 13 partial baskets, this guard has no measured benefit.

For those 45 subsequent orders, matched exchange timestamps put creation 1.271–5.766 seconds after the cancellation's final update (median 3.054 seconds). The saved records include a local dispatch start on 27/45 later orders but no independently timestamped local receipt for their preceding cancellation. Only 22 of those 27 local wall-clock readings were numerically later than the recorded exchange update. Comparing clocks across host and venue cannot establish exact acknowledgment latency. The exchange ordering, serial code path and actual fees are measurable. The effective result of changed live execution remains unobserved.

The offline verifier joins the 93 original four-slot plans to the original Trades workbook, 418 actual fills and all corresponding fee postings. It independently reconstructs the removed set from exchange timestamps, then checks its net against original workbook values. The report publishes only aggregate counts and sums. No order, ledger, workbook or execution policy was changed. [Aggregate audit](ioc_cancel_guard.py) · [Earlier basket ranking study](ledger_polarity_readout.md) · [Original fee reconciliation](external_fee_effect_readout.md)

