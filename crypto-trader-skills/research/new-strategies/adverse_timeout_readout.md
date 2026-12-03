# Did exiting after four minutes of broad losses improve results?

The proposed exit after five minutes **increased losses** on both matched public price samples. It did not change the number of net winners. The original 62 R6 entry proposals and entry admission rules were held fixed. The decision used the mark candle that closed at t+4 minutes, then allowed a full extra minute before the attempted exit. BTC and ETH both had to be in the red, and the basket's combined gross loss had to exceed the stressed estimated round-trip charges. Ordinary brackets retained priority.

| Public price reference | Matched standalone closes | Original base net | Adjusted base net | Original stressed net | Adjusted stressed net | Wins under either policy |
|---|---:|---:|---:|---:|---:|---:|
| Delta India demo | 14 | −$12.42 | −$14.35 | −$17.90 | −$19.84 | 4 |
| Delta India production | 62 | −$40.88 | −$44.26 | −$65.38 | −$68.76 | 21 |

Only five production closes changed, all in November 19–25 UTC. Their total adjustment was −$3.38136 after normal costs. November 26–December 2 had zero changes and its common 15 production cases lost $1.96 after normal costs. Same-entry comparisons can overlap. In the separate chronological production accounts, both policies closed 37 baskets. The original ended **−$23.16** with $23.84 drawdown, and the adjusted policy ended **−$24.65** with $24.65 drawdown. The adjusted account had one additional winning basket on its own entry path.

Demo had three valid standalone early signals. Two priced, both at a loss. The November 19 entry at 15:15 UTC had an unobservable original exit and a −$3.49504 early outcome. The November 22 entrant was priceable under both policies and was $1.93822 worse when cut early. A November 24 activation lacked the required execution input and stays unresolved. The adjusted chronological demo account priced four closes before pausing on an unknown exit. Its known cash changes sum to −$4.79; final P&L and drawdown remain unknown. The original demo chronological outcome was also unknown. No account P&L was produced by this study.

This implementation recalculated both original price tapes and checked them against the sealed baseline before applying the new rule. It charges 5.9 bp fees and 3 bp execution allowance per side, with both raised by 50% under stress. Minute volumes are retrospective eligibility checks and cannot establish displayed size, timely receipt or queue position. These dates are development evidence. An independent rational-price reconstruction checked the delay, bracket priority, exact exit costs and original baseline comparisons.

[Frozen protocol](adverse_timeout_protocol.md) · [Replay](adverse_timeout.py) · [Saved evidence](adverse_timeout_results.json.gz) · [Original R6 comparison](r6_session_transport_readout.md)
