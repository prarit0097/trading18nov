# Does a move in the quarterly futures premium predict the next ten minutes?

**Decision: reject this candidate for the four-coin demo strategy.** The registered BTC and ETH quarterly-minus-perpetual rule signalled at 521 of 3,600 opportunities. On 2026 production data, only 38 of 204 independently priced standalone baskets finished ahead after costs (18.6%). They lost $41.10 before costs and $209.66 after costs. Both reversing the signal and buying all four coins did better on matched clocks in each 2026 block. These modeled baskets do not add any account fills to the trading ledger.

## Standalone basket results

Each signal puts three contracts on each of BTCUSD, ETHUSD, SOLUSD and XRPUSD in one common direction. The planner starts each standalone observation at $136.80. Net deducts 5.9 basis points of fees and 3 basis points of modeled execution drag per side. Stress multiplies both costs by 1.5. Controls pass their own reserve checks. All displayed sums use the unrounded event values.

| Venue and inclusive UTC block | Signals / clocks | Positive / settled | Gross USD | Fees USD | Drag USD | Net USD | Stress net USD | Reverse net USD | Buy-only net USD |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Production, Sep 1–15 2025 | 126 / 1,080 | 0 settled | — | — | — | — | — | — | — |
| Production, Nov 1–15 2025 | 172 / 1,080 | 0 settled | — | — | — | — | — | — | — |
| Production, Nov 11–20 2026 | 121 / 720 | 26 / 116 | −17.75 | 65.35 | 33.23 | −116.33 | −165.62 | −81.85 | −90.22 |
| Production, Nov 22–Dec 1 2026 | 102 / 720 | 12 / 88 | −23.36 | 46.39 | 23.59 | −93.33 | −128.32 | −47.30 | −71.03 |
| Testnet, Sep 1–15 and Nov 1–15 2025 | 298 / 2,160 | 0 settled | — | — | — | — | — | — | — |
| Testnet, Nov 11–20 2026 | 121 / 720 | 9 / 24 | −0.33 | 13.41 | 6.82 | −20.55 | −30.66 | −20.11 | −19.30 |
| Testnet, Nov 22–Dec 1 2026 | 102 / 720 | 0 / 4 | −9.50 | 2.11 | 1.07 | −12.68 | −14.27 | +5.13 | −1.16 |

Both venues use identical signals. The 2025 testnet archives returned no relevant minute bars. In production, all 298 signals exceeded the 80% budget even with every leg at 5× leverage before reserve fees. On the 2025 production mark-price diagnostic, separate from admission, the candidate won 20/126 and 48/172 and scored −$261.68 and −$260.63 after modeled costs. November's matched reverse and buy-only mark diagnostics were −$292.46 and −$315.36, so the candidate did relatively better in that block while having negative net movement after costs.

## Running account and missing outcomes

The chronological account updates cash, drawdown and realized leg losses per India day. An admitted entry whose exit cannot be priced suspends that venue/block. The candles supply aggregate traded volume. They leave the timing of individual prints, intrabar trigger sequence, bid/ask spread, queue priority, funding payments and actual fills unknown. The fill model requires at least three reported contracts in each entry/exit minute, treats a mark stop or target as known on minute close, and uses the traded opening price of the immediately following minute. A missing required minute remains unresolved. Current published contract parameters were used historically; historic fee and risk parameter schedules were not established for each date.

| 2026 block | Production chronological result | Testnet chronological result |
| --- | --- | --- |
| Nov 11–20 | 2 wins in 22 priced baskets. Terminal modeled net −$29.37 and closed-equity maximum drawdown $29.37. | No priced basket before the first unknown exit. Terminal P&L undefined. |
| Nov 22–Dec 1 | 0 wins in 8 priced baskets before an unknown exit. Known net −$8.23, terminal P&L undefined. | 0 wins in 1 priced basket before an unknown exit. Known net −$0.00787, terminal P&L undefined. |

On 2026 testnet, 14 admitted standalone candidate exits in the first block and one in the second could not be resolved. On production there were two unresolved standalone candidate exits in the second block. The conditional win rates omit these unknowns. The 2025 historical transfer and prior-use 2026 markets provide no prospective live qualification.

## Reproduction

The [registration](calendar_impulse_protocol.md) fixes the 15-minute innovation, twelve disjoint comparison intervals, five-minute embargo, same-sign requirement, volume test for all four signal streams, full calendar and controls. The [public source capture](calendar_impulse_capture.py) records 216 daily Binance ZIPs verified against the publisher’s SHA-256 checksums covering BTC and ETH perpetual and dated futures, including warm-up days, plus hashed public Delta source responses or existing testnet archive manifest entries. The [portable inputs](calendar_impulse_inputs.json.gz) include only the needed instrument observations and archive references. Their SHA-256 is `f5f1024fb32d261a4fb770d32ab806b25062496286fd5ea9d20888fd82c28b93`.

Run `python -B calendar_impulse.py` to replay all blocks against the [published per-clock results](calendar_impulse_results.json.gz), SHA-256 `19e0800a654aba84fbe40f853c4d521d510973469091898580dc53918180e4eb`. Run `python -B calendar_impulse_verify.py` for the independent audit. It reconstructed all 3,600 clocks using changes in the quarterly/perpetual price ratio, all 521 signals, all 298 2025 margin lower bounds and 3,124 leg checks across standalone controls and chronological records, including unknown leg outcomes. It independently checked marks, modeled net, stressed net, reserves on admitted baskets, matched controls and terminal drawdown. With `--check-cache`, all 216 original local ZIPs matched their archive hashes.

