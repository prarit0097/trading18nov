# Forward check of the ten-minute volatility gate

**Initial checkpoint, December 3, 2026 at 04:41:31 UTC.** All 129 enrolled decision times were still ahead. Neither a win rate nor a net dollar result exists for either group. The registration was recorded at 04:40:22.938 UTC, before the first decision at 05:05. The last enrolled decision is December 4 at 23:35 UTC.

The [July/August study](vol_budget_protocol.md) tested whether recent movement could cover trading costs, using production candle openings. This transfer takes its recent movement from the original native Delta testnet candle responses and measures the subsequent ten minutes against two public order-book snapshots. A decision must finish before any of the four entry requests. A basket needs three displayed contracts on both sides for each of BTC, ETH, SOL and XRP at both timestamps. The snapshots establish displayed prices and size at capture. They do not establish a fill, funding payment or intraperiod stop or target execution.

Read selected and declined groups separately. For each, the highest result across sixteen hindsight direction choices estimates the room available to a perfect direction choice after the risk checks. The other two rules know their directions before entry. One follows each coin’s last ten-minute change and the other buys all four. Compare each rule’s priced denominator, wins and mean net under both the base and 1.5× cost assumptions. A missing receipt, slow response or risk veto can reduce the denominator even when the historical gate is known.

| Evidence | Purpose |
| --- | --- |
| [Protocol](vol_forward_protocol.md) and [registration](vol_forward_registration.json) | Frozen feature, timing, budget, comparison rules, pinned sources and the complete 129-clock calendar |
| [Receipt snapshot](vol_forward_inputs.json.gz) and [result](vol_forward_results.json) | Replayable as-of inputs and per-clock classification or outcome |
| [Evaluator](vol_forward.py) and [independent checks](vol_forward_checks.py) | Rebuild and validate cohort counts, timing, risk, crossed prices and economic calculations |

From this folder, `python -B vol_forward.py verify` verifies the portable published snapshot offline. `python -B -m unittest vol_forward_checks -v` runs eight synthetic tests. On the observer host, `python -B vol_forward.py publish` makes a new checkpoint by reading the existing local receipt stores. It sends no quote request or order. Missing clocks stay visible.

