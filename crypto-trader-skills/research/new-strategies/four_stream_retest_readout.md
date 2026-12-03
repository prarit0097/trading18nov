# Did both BTC and ETH hold their breakout levels at a retest?

No scheduled decision produced a retest in the same direction on both the trade and mark streams of both anchors. The rule produced **zero candidates across 1,008 scheduled clocks**. With no entries, there is no win rate or per-trade result to report. Neither removing the projection gate nor applying the gated rule created an eligible basket. No account order was placed.

| 2026 UTC window | Scheduled | Anchor history missing | Complete anchor clocks | BTC trade and mark agreed | ETH trade and mark agreed | Both anchors agreed |
|---|---:|---:|---:|---:|---:|---:|
| July 14–20 | 504 | 14 | 490 | 6 | 9 | 0 |
| Nov 25–Dec 1 | 504 | 14 | 490 | 3 | 10 | 0 |

The rule uses each stream's own completed 15-minute reference, five-minute breakout and five-minute retest. The breakout must close outside the old range. During the retest, at least one minute must revisit that edge while all five closes stay outside. Touching the opposite edge rejects the signal. The most recent feature ends one minute before entry. The single-stream and single-anchor counts diagnose why confirmation failed. They are separate observations and could not lead to a trade under the registered rule.

The missing clocks were 00:05 and 00:20 UTC on each of the fourteen dates. Their feature windows run partially through the daily boundaries of the original raw files. All remaining 980 clocks had the required anchor observations. The earlier compressed range rule used an activity regime on a single trade stream. This study instead requires both mark and trade to give a contemporaneous retest on both BTC and ETH. July and November were previously used by other research and are development data.

The scope and quote availability do not establish that a looser rule would earn its costs. Ready venue depth, funding, mark and trade provenance, leverage, original free margin and actual fill evidence remain separate from a candle pattern. Retain the empty candidate set and the original dates. This scope supplies no basis to qualify a demo strategy.

[Frozen specification](four_stream_retest_protocol.md) · [Replay](four_stream_retest.py) · [Result hashes and counts](four_stream_retest_results.json.gz)
