# Could better directions have rescued the priced response trades?

Of 101 historically priceable standalone lag-response baskets, 98 allowed a complete like-for-like replay of all 16 long/short combinations. On 45 of those 98, every direction lost or broke even after modeled costs. On 53, at least one direction would have won with hindsight. With costs raised by half, the latter count fell to 34. A fixed side combination lost money in both ten-day blocks for every one of the 16 choices. This identifies two distinct problems: a losing direction forecast and entry times when direction alone could not cover costs. [Original study](lag_response_protocol.md) · [Matched direction results](lag_direction_results.json)

| Historical windows (UTC) | Originally priced | All 16 priced | At least one profitable direction | At least one under stressed costs | Win share for a uniform random direction on the common clocks |
|---|---:|---:|---:|---:|---:|
| November 11–20 |64|63|36|21|15.1%|
| November 22–December 1 |37|35|17|13|14.6%|

All legs use three contracts, with the same margin, risk, stop/target and ten-minute rules as the original standalone replay. The baseline considers each direction equally on each of the matched clocks. A winning counterfactual chosen after the exit supplies a sample opportunity ceiling. Neither the ceiling nor the random baseline estimates a tradable probability. Three incompletely matched baskets and the original study's unpriced exits remain outside this comparison. [Reproduce from the original market inputs](lag_direction.py)
