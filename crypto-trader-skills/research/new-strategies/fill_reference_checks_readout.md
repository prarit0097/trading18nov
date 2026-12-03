# How much of the demo loss can the fill references explain?

The original workbook, 418 taker fills and 632 wallet postings reconcile to **−$23.90119818 across 209 closed long positions**. The 208 nonzero trading cashflows sum to −$2.06400, commission on both sides sums to $21.80788456 and six signed funding postings sum to −$0.02931362. One position had zero trading cashflow. The independent reconstruction matched every published attribution field and the selector results for all 65 baskets, both chronological halves, each coin and the fixed four-coin subset.

### Genuine pre-submit quoted prices

Order-linked preflight receipts contained a ticker bid and ask on **139/209 entries**. BTC coverage was 32/47, ETH 40/61, SOL 24/36, XRP 38/60 and DOGE 5/5. The other 70 matched order records had no preflight quote. Across the 139 receipts, the local quote check occurred before local submission. The interval from exchange ticker timestamp to exchange fill timestamp ranged from 1.114 to 8.133 seconds with a median of 3.417 seconds. The receipts did not retain quantity at the quoted prices.

| Buy-side benchmark on the same 139 entries | Aggregate USD |
|---|---:|
| Pre-submit ask above pre-submit midpoint, weighted by quantity | +0.81075 |
| Actual fill price above pre-submit ask, weighted by quantity | −0.52500 |
| Actual fill price above pre-submit midpoint, weighted by quantity | +0.28575 |
| Actual fill price above the mark attached to that fill, weighted by quantity | +0.62972269 |

Of 139 fills, 49 bought below the earlier ask, 62 at it, and 28 above it. The $0.28575 is a measured midpoint comparison. Changes in the quote during the intervening seconds and the unobserved quantity at the touch prevent identifying a pure spread or market-impact cost. The per-order closing-attempt records contained no bid/ask. A separate check of captured 15/30-minute shadow books and candidate depth snapshots found zero matches at a three-second or 15-second freshness budget, requiring three displayed contracts on both sides and correct source/receipt chronology. Entry snapshots also had to be available by basket creation. The protective quote tape started after the final campaign close.

### How far can substitution of the fill mark change the result?

The exchange attached a mark and a spot reference to each fill. The references carry no order-book size, queue or bid/ask. Below, actual sizes, charged commissions, times and funding are held fixed. For each side the calculation replaces only a price worse than its same-fill mark and keeps every more favorable price. This is the most generous improvement available from that specific substitution.

| Price substitution | Maximum gain vs actual | Hypothetical net | Winning positions |
|---|---:|---:|---:|
| None | $0 | −$23.90119818 | 49/209 |
| Only adverse entry differences | $1.33054132 | −$22.57065686 | 53/209 |
| Only adverse exit differences | $1.57874783 | −$22.32245035 | 53/209 |
| Both sides, retaining favorable fills | $2.90928915 | −$20.99190903 | 56/209 |

With every entry and exit marked, including forfeiting favorable deviations, hypothetical net was −$21.44629577. Available records establish no upper limit on what a different executable order, timing or trading strategy might have earned. They support the narrower conclusion that replacing adverse prices by these reference marks would still leave a material loss.

### Causal selector check

Filtering all prior exits directly by original creation time reproduced 13 accepted baskets, four winners and **−$4.30023278**. The earlier 32 baskets yielded 3/6 accepted winners and −$1.80592511. The later 33 yielded 1/7 and −$2.49430767. The exact BTC/ETH/SOL/XRP subset had 1/5 accepted winners and −$3.47654334. Every exchange commission posting used as prior evidence predates its next evaluated basket. Local receipt time of each reference is unavailable. The original campaign supplied observations even for baskets this simulated filter would have skipped.

Only grouped metrics are exported. On the original host, run `python -B fill_reference_checks.py` to repeat the read-only check using the local ledger, order journal, wallet postings, research captures and original workbook. [Independent aggregate results](fill_reference_checks_results.json) · [Original protocol](fill_reference_protocol.md) · [Original decomposition](fill_reference_results.json)
