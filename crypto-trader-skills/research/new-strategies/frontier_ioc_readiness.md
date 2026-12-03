# Frontier demo pilot readiness

The replacement study has one registered observation at **17:45 UTC on December 3, 2026**. The earlier 16:25 opportunity expired unobserved. The new register was written at 17:14:58.582 UTC and fingerprints 42 files, including the original strategy, pricing inputs, recorder, portfolio planner, operator and tests. Its SHA-256 is `b71b783405401ea269bd1003527da4c37aa6b0f5084b5db71933cfd0e7047491`. The 16:25 register retains its original digest `1a85f832618da39a6b02b35de828f440021c442ee31987cc09dbb4fd41ed1349`. This checkpoint records software readiness. No venue action or account return occurred in these tests.

## Why the earlier positive public signal was insufficient

At 15:25:35 UTC the original positive signal proposed a BTC buy. Its cap was $53,841.10, its stop was $53,302.60, and its target was $54,918.00. The published BTC mark was $55,188.03666433, already **$270.03666433 above the target**. BTC also exceeded the 30 bp spread limit. The verified historical quotes and mark exclude the entire four-leg basket despite its positive modeled price differential. The native mark is the exchange's published reference price, while an IOC order trades against available bids or offers.

## Verified behavior

Sixteen offline regression cases passed on the finalized study identity using the locally installed Delta MCP 0.7.2 environment. The eight original end-to-end cases exercised an injected exchange. In the full case, four three-contract entries led to four reduce-only exits at the 600-second deadline, verified synthetic after-fee P&L of −$0.08, and an idempotent second settlement read. A lost acknowledgement produced one owned entry and one reducing exit. A partial second leg reduced three BTC contracts and one ETH contract. Fresh-entry permission disappearing after the first leg allowed only its reducing exit. The remaining original cases verified hash substitution, cash limits, adverse repricing, mark protection and the prior public window exclusion.

Eight additional cases verified strict mark equality at the stop or target, the real 15:25 BTC exclusion, a nonmarketable cap, zero and marginally negative aggregate room, price-cap reserve recalculation, mismatched private instrument and tick, and every historical mark against the final bracket. They also checked source cutoff coverage, expired or modified witness receipts, absent earlier clocks, callback/monotonic disagreement, exactly 15% reserve, a missing five-hour reading, a stale quota receipt, owner hold, orphan venue acknowledgement, mismatched settlement identity and a wrong prior settlement count. The tests verify these paths on a controlled clock. They do not estimate real venue acceptance, latency, slippage or profitability.

## Reproduction and observation

From the new-strategies research folder, set PYTHONPATH to the crypto-trader-skills project and use the existing pinned Delta MCP 0.7.2 Python with assertions enabled. If the system drive is full, point TMP and TEMP to scratch with free space. The following three commands read source or run synthetic checks.

```
python -B frontier_ioc_capture.py check
python -B -m unittest frontier_ioc_safety_checks.Scope frontier_ioc_checks.Checks
python -B frontier_ioc_capture.py inspect
```

The third command reads only this study's exact recorded interval. Before the registration has a complete set of on-time inputs it may report that the witness is unavailable. Public collection has a separate explicit entry, `python -B frontier_ioc_capture.py observe`, which must start before 17:44:25 UTC. Public data, including late or incomplete observations, can be audited after capture. No observation starts a private operator.

The lead owns any separate account decision. The read-only private preview and opt-in operator require a fresh complete native signal, matching authenticated product/price evidence, two-sided depth, combined cash and risk checks, ordinary usage and sufficient reserve. On a rejected or incomplete gate the study cannot move to another clock. Four sequential IOC legs must all be sent before 17:46:00 UTC. A late or partial admission can therefore produce fewer than four filled legs. A touched bracket, partial fill or loss of permission suspends further entries and reconciles owned exposure. The restart path can confirm previous activity and reduce owned inventory. The settlement report must verify exchange fills, fees, funding and wallet entries; a missing receipt cannot count as a completed trade.
