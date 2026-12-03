# Four-coin passive quotes on December 2–3, 2026

The registered four-coin quote produced **zero seconds with positive modeled room after costs**. Removing the 1 bp per-side execution allowance still produced zero positive seconds when both quotes improved by one tick. One December 3 bucket at the unchanged touch became positive under commission alone. This separate sensitivity leaves the decision to withhold a new demo pilot intact.

### Clock and quote coverage

| Archive and clock rule | Complete books / scheduled seconds | Joint one-tick improvement possible | Positive at improved quotes, registered / fee-only | Positive at unchanged touch, registered / fee-only |
|---|---:|---:|---:|---:|
| Dec 2, strict L1 | 508 / 1,305 | 0 / 508 | No eligible quotes | 0 / 0 of 508 |
| Dec 3, strict L2 | 0 / 1,803 | No eligible books | Unmeasurable | Unmeasurable |
| Dec 3, relative L2 | 811 / 1,803 | 3 / 811 | 0 / 0 of 3 | 0 / 1 of 811 |

Dec 2 uses whole seconds near a BTC receipt within funding-clear, uninterrupted ten-minute subscription intervals. Dec 3 uses three registered windows of 601 one-second buckets. Each bucket selects the first received book for each instrument. The December 3 rows describe the same windows evaluated twice. At least one exchange publication timestamp exceeded its own local receipt in every one of the 811 otherwise usable buckets. The largest such difference within each bucket ranged from 85.969 to 131.819 ms.

ETH constrained the basket. Its original spread was one tick in all 508 usable December 2 seconds. On December 3 it was one tick in 805 of 811 buckets and two ticks in three more. With a one-tick spread, raising the bid and lowering the ask each by one tick moves each leg to the existing opposite touch. The new bid exceeds the new ask. At two ticks both new prices coincide. Only an original spread of at least three ticks leaves a distinct passive bid and offer after the adjustment. BTC also had two one-tick spreads on December 3. SOL and XRP had at least three ticks in every complete bucket.

### Cost of both sides at the best registered second in each row

USD amounts below are for three contracts in each of BTC, ETH, SOL and XRP together. Commission is a modeled 2.36 bp on each side. The allowance is 1 bp on each side. The original bid and ask have the same combined notional as the symmetrically improved bid and ask.

| Archive and quotes | Gross width | Commission | Room after commission alone | Execution allowance | Registered net room | Net at 1.5× combined costs |
|---|---:|---:|---:|---:|---:|---:|
| Dec 2 strict, unchanged touch | 0.072000 | 0.213766 | −0.141766 | 0.090579 | −0.232344 | −0.384517 |
| Dec 3 relative, both improved | 0.061200 | 0.210615 | −0.149415 | 0.089244 | −0.238659 | −0.388588 |
| Dec 3 relative, unchanged touch | 0.299100 | 0.210743 | +0.088357 | 0.089298 | −0.000941 | −0.150961 |

The one commission-only positive bucket started at 03:47:10 UTC on December 3. SOL contributed $0.2946 of the $0.2991 gross width. ETH had a one-tick spread. First local receipts across the four instruments spanned 111 ms and all four publications failed strict chronology. Break-even total cost for that snapshot was 3.349465 bp per side, just below the registered 3.36 bp. Capturing its width would have required buying and selling the specified quantity on each book at the quoted prices. Displayed resting size and a quote within the same one-second bucket establish neither queue position nor those eight fills. Realized P&L is unknown.

### Reproduction

Run `python -B passive_room_checks.py` beside the study to rebuild all published counts, fee sensitivities and quote geometry from the portable evidence. Supply `--raw-root F:/Trade-research-scratch` to additionally rebuild the strict L1 quotes from the nine sealed December 2 chunks and the first L2 observations from the December 3 terminal tape. Both paths were checked. The comparison uses exact decimal arithmetic. The original capture SHA-256 is recorded in [the independent results](passive_room_checks_results.json); the decision rules are in [the original protocol](passive_room_protocol.md).
