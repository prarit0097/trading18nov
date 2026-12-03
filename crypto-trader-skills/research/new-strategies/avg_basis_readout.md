# Did the first averaging entry recover its original cost basis?

Workbook strategy #1961 produced fourteen qualifying paired entries across two seven-day periods. Eleven passed the predeclared cost test. None of their anchor markets reached the two-entry cost basis in the next ten minutes on either historical venue. The production-candle model lost $0.51 at base costs across ten priced baskets, and lost $4.64 at stressed costs. The demo market supplied just one completed basket, which lost $0.38. One November exit remains unknown. These results give no basis for deploying this adaptation.

## Gated four-coin results in USD

| Period (UTC, 2026) | Public data venue | Priced / offered | Wins | Gross | Trading fees | Execution allowance | Net | Stressed net | Closed-basket max drawdown |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| July 14–20 | Native demo | 1 / 5 | 0 | 0.49050 | 0.58002 | 0.29493 | −0.38445 | −0.82192 | 0.38445 |
| July 14–20 | Production | 4 / 5 | 2 | 3.50700 | 2.31792 | 1.17860 | +0.01048 | −1.73778 | 1.48354 |
| Nov 25–Dec 1 | Native demo | 0 / 6 | — | — | — | — | — | — | — |
| Nov 25–Dec 1 | Production | 6 / 6 | 3 | 4.24860 | 3.16225 | 1.60792 | −0.52157 | −2.90666 | 1.72018 |

Each period resets the hypothetical account to $136.80. The total across periods sums those independent dollar results. July demo rejected two clocks for planning activity and two for entry volume. July production rejected one for entry volume. November demo rejected three clocks for planning activity. The fourth had an unpriced exit and the chronological account suspended its final two decisions. Its final P&L and drawdown are unknown. Trading fees are 5.9 basis points per side and the execution allowance is 3 bp per side. Stress multiplies both costs by 1.5. The three-contract minute-volume requirement cannot establish an executable quote, actual size at a given price or queue position. No account orders or realized account P&L were involved.

## Source, comparison and limitations

The original PineTS simulation of RSI Top Strategy enters a base lot and submits an equal-size averaging limit 1.5% away. This study isolates the first named AvgL or AvgS that the pinned simulator fills while its earlier base lot remains open. A replay truncated at the source candle confirmed both recorded entries, prices and quantities. A basket qualifies only when the source price can recover to that average with room for the stressed costs defined in [the frozen protocol](avg_basis_protocol.md). The test uses the resulting BTC or ETH direction to model three contracts each of BTC, ETH, SOL and XRP. The original 1% stop, 2% target, 10-minute exit and financial limits apply. Strategy #1961 was selected after workbook screening. The two periods were previously studied with other rules. [Original source](https://www.fmz.com/strategy/478739)

Both blocks contain 504 scheduled clocks. July had 491 without qualifying open pairs, eight missing active source candles, and five directed signals. November had 492 without pairs, three missing active source candles and nine paired entries. Three November entries failed the cost test. The native engine resets across gaps. An earlier implementation retained a prior segment’s unresolved ETH lots and omitted four November pairs. The corrected full and truncated source replays both restrict open lots to their current contiguous segment. A regression fixture reproduces the false exclusion, and a second scanner reconstructs all 1,008 scheduled classifications from minute archives and the simulator lot record. The single native and four production priced July signals all pointed short, so the reverse and always-long controls coincide on those priced observations. Both July production controls lost $7.00352. November production reverse lost $9.01877 and always-long lost $4.71977. Shared times, overlapping control directions, two market feeds and multiple currency legs do not provide independent replication.

A second test replaced the anchor's original profit target with its nearer, tick-rounded basis whenever the normal gate admitted a basket. This changed zero observable exits. The November demo basket missing its required exit also remained unresolved under the alternative. Independently inspecting all ten published one-minute mark ranges at every gated clock found zero touches in 5/5 complete July paths and zero in 6/6 November paths on each venue, including declined clocks. Each signal had a single eligible anchor. The untouched basis cannot explain an earlier protective exit. Both production periods became unprofitable with the registered stress allowance.

The independent source review ran 1,994 broker prefixes, one per anchor at all 997 usable clocks. Each was truncated at the exact decision bar in its contiguous segment, including all clocks where the main replay found no pair. It produced the exact same 14 matched base and add lots, without extra or missing matches. Two concurrent runs with isolated temporary workspaces also reproduced the same sealed result. A shared temporary directory had previously let concurrent runs overwrite one another's inputs.

## Replay evidence

Run `python -B avg_basis_checks.py` in this folder to verify the source-lot and registered-cost arithmetic, the complete mark coverage, and 132 independently repriced legs across candidate, reverse and long. The results pack contains the original simulator's lot observations, per-clock exclusions, chronological accounts, alternate-exit diagnostics and SHA-256 digests of six already-published minute archives. The original strategy text is kept at its pinned public source. The full source replay `python -B avg_basis_replay.py` also needs the original catalogue's locally cached PineTS engine and July/November replay dependencies used by the adjacent studies. It writes intermediate working files to the research scratch directory. [Results](avg_basis_results.json.gz) · [Independent check](avg_basis_checks.py) · [Full replay](avg_basis_replay.py)

| SHA-256 fingerprint | Value |
|---|---|
| Original archived public source bytes | 387e76a100f9762b045c9da7e7adae4369ad510f7d6e101221fbe3f4b14760cc |
| Frozen protocol, LF | aa3d487986cd0e82a68a419659e7e0c7904a0f7e70a6b218a636c204d05a31e9 |
| Compressed public result pack | 836149f2eb4dfbd031388ea8a5b61a3fcc5eafe7e8808f24a18b55fe3cd85fed |
