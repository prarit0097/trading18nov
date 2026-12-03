# Did the original deleveraging reversals survive one-minute pricing?

The July five-minute model closed two profitable four-coin baskets after base costs. Together they earned $1.02873, or $0.17885 at stressed costs. On July 17 the one-minute demo model still earned $0.23662 stressed, including $0.27386 from SOL and -$0.03723 from the other three coins combined. Matched production prices lost $0.05606. On July 20 the demo ETH entry minute traded one contract, short of the required three. Its return is unknown. None of the two dates with complete four-coin pricing on both venues produced a stressed profit on both venues.

| Original decision (UTC, 2026) | Original 5m base USD | Original 5m stress USD | Demo 1m stress USD | Production 1m stress USD | Demo / production all-long stress USD |
|---|---:|---:|---:|---:|---|
| July 17 14:25 | +0.65575 | +0.23662 | +0.23662 | -0.05606 | -2.75138 / -2.45846 |
| July 20 00:45 | +0.37298 | -0.05777 | Unknown | +0.28480 | Unknown / -2.86940 |
| August 19 15:05 | -6.09700 | -6.56070 | -4.51287 | -6.35313 | +1.79006 / +2.10683 |

These three observations cover every settled basket of the original deleveraging reversal rule across July, August and September. July had another two unknown entries and one unknown exit that suspended the original path. Of 52 August signals, 51 hit planning vetoes. All 21 September signals hit planning vetoes. Dollar sums for settled baskets leave the July terminal account result unknown. In all three tested baskets the rule shorted the four coins. Reversing it gives the same side assignment as the all-long control.

## What was tested

The comparison evaluates every original settlement independently at its original time with its original starting cash and daily loss, rerunning margin and risk checks. It requires three contracts of entry and exit minute volume per coin. A completed mark minute can trigger a 1% stop or 2% target, with an execution proxy at the next minute open, a favorable target cap, and a ten-minute deadline. Fees cost 5.9 bp and execution drag costs 3 bp per side; the stressed column charges 1.5 times both. Trade volume in a minute establishes neither displayed depth at the open nor an actual fill.

All three holds avoid hourly funding boundaries, including both endpoints. The model has no realized funding payment or trading-account settlement. The planning engine calculates buy-oriented limit prices for capital reserves even on short research signals. Original executable sell limits, IOC dispatches, and book queues for these short entries are unavailable. This sensitivity tests prices and volume, not order execution.

Run `python -B deleveraging_1m_check.py` in this folder for a portable replay of the three clocks on both venues and all three arms. With the original public production response cache, add `--raw-cache <original-response-cache>` to verify the 24 complete response bodies and regenerate the portable slice in memory. Demo rows come from the four previously published native minute packs, covering 24 URL and response-hash references for the selected clocks. [Original cohort](round6-report.md) · [Registered audit](deleveraging_1m_protocol.md) · [Portable production evidence](deleveraging_1m_evidence.json.gz) · [Detailed results](deleveraging_1m_results.json.gz)
