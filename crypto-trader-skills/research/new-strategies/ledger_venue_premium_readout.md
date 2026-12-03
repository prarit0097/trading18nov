# Could prior demo and production prices identify costly entries?

The four-coin demo baskets lost $15.45671 across 31 verified trades. At 11 decisions, BTC, ETH, SOL and XRP all had active trade data and mark prices on both venues in the registered prior minute. The estimated basket premium ranged from -5.740 to +1.263 basis points. **None reached the 17.8 bp veto.** The 11 baskets the control would admit had one win and lost $8.84069 after actual fees. Consequently the experiment cannot estimate how a vetoed basket would have performed.

| Original baskets | Baskets | Wins | Actual gross USD | Actual commissions USD | Actual net USD |
|---|---:|---:|---:|---:|---:|
| All four pre-entry inputs available and within the limit | 11 | 1 | -3.33150 | 5.50919 | -8.84069 |
| All four available and above the limit | 0 | — | — | — | — |
| Incomplete pre-entry evidence | 20 | 6 | +3.36900 | 9.98502 | -6.61602 |
| All original four-coin baskets | 31 | 7 | +0.03750 | 15.49421 | -15.45671 |

Funding on these 124 verified legs totaled zero. Every basket in the incomplete-input row actually traded and settled. In all 20 such baskets at least one demo coin had zero volume in the feature minute. Two also had zero volume on production. The counts overlap. That 20-basket outcome is available retrospectively; the proposed control could not have classified it at entry.

For each coin the diagnostic compares the prior demo trade-close/mark-close ratio with the production ratio and translates the excess into dollars using the production mark and three original contracts. The basket premium is the resulting sum divided by its production-mark notional. The exact minute ends between 60 and 120 seconds before each original basket decision; archived exchange timestamps do not record when that candle reached a client. Individual prior observations were measurable for 95/124 legs, including those from partially observed baskets. Their predicted excess summed to -$1.01196. Those same buys actually cost $0.62363 above the contemporaneous demo mark attached to the fill. The prior estimate and observed difference had the same sign in 44/95 cases. The reference prices and timestamps differ, so this is a forecast comparison. A mark is not an executable quote.

In the November 18 UTC segment two baskets had sufficient evidence and lost $0.65097. In the November 19 UTC segment nine had evidence and lost $8.18972. Both segments belonged to November 19 in India. These observations support testing pre-submit bid/ask and executable depth directly before relying on this particular candle-price gate. They supply no vetoed examples or independent second market day.

Run `python -B ledger_venue_premium_check.py` to verify source-manifest fingerprints, the registration, the accounting identities and all day/group totals. For an owner-side offline reconstruction add `--ledger-dir <original-ledger-directory> --workbook <original-trade1.xlsx> --source-cache <original-public-archive-cache>`. The checker reconciles the actual executions and costs using two existing readers, verifies all 18 source receipts and cross-checks the premium threshold in exact rational arithmetic. [Registered rule](ledger_venue_premium_protocol.md) · [Aggregate results and public source fingerprints](ledger_venue_premium_results.json)
