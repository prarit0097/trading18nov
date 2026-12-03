# Can similar historical days identify a winning basket?

The cost filter admitted zero simulated baskets in 30 held-out calendar days. Of 1,712 four-coin directional forecasts, the unfiltered directions would have covered estimated fees and execution costs at just 164 ten-minute mark endpoints (9.58%). Always long covered them at 217 of those same 1,712 endpoints (12.68%). These figures measure directional forecasts on mark prices. The policy itself abstained, so it has no observed win rate or trade P&L. [Frozen test design](day_analogue_protocol.md) · [Full results](day_analogue_results.json)

| UTC test block | Scheduled | Incomplete history | Zero direction | Four directions | Wins if all forecasts taken | Always-long wins | Passed both cost checks |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| October 1–15 | 1,080 | 244 | 46 | 790 | 57 | 74 | 0 |
| November 1–15 | 1,080 | 140 | 18 | 922 | 107 | 143 | 0 |

The training library contained 3,686 historical examples from 76 dates through August. Each prediction used one example per date. Eleven distinct dates determined direction and the next eleven tested whether trading in that direction had covered costs under stress. Only one November forecast had at least six wins among its eleven cost checks, and its mean stressed return was negative or zero. October had no six-win forecast. On the identical eligible clocks, following every predicted direction would have produced summed hypothetical net markouts of −$925.12 in October and −$907.89 in November. These ignore position admission, stops, targets and fill prices. They cannot be booked as a portfolio loss.

A second calculation reconstructed all training dates, ranked individual examples globally, kept only the nearest example per date, repriced the eleven projected round trips and independently verified every test block's vote distribution, admissions, directional wins and candidate markout total. Both blocks failed the historical qualification. The next registered public and account tests operate on their own rules. [Scorer](day_analogue.py) · [Independent check](day_analogue_checks.py)
