# Five-minute exit room on the same four-coin basket

This compares first and second exit opportunities on the same entry. It uses six previously analyzed native Delta demo periods, four markets with three contracts each, and identical stressed costs. Of 8,640 scheduled clocks, 4,931 had all four entry and ten-minute trade opens with minimum volume three. Of those, **4,354** also had all four five-minute endpoints. Only these matched cases enter the comparison.

| Choice of direction | Positive at 5m | Positive at 10m | Positive at either exit | Additional 5m-only positive cases |
|---|---:|---:|---:|---:|
| Best independent direction for each leg, hindsight | 722 | 1,152 | 1,349 | 197 |
| Best common direction for four legs, hindsight | 698 | 1,112 | 1,318 | 206 |
| Always long | 349 | 547 | 683 | 136 |
| Always short | 349 | 565 | 681 | 116 |

For common-direction baskets, the hindsight ceiling increased from **25.54%** at the ten-minute exit to **30.27%** with either exit. The five-minute deadline alone had fewer winning opportunities than ten minutes. The 206 additional cases show room for an observable early-exit rule, with an upper bound that assumes the best exit is already known. The table does not imply that all 206 cases can be captured without losing later winners. No target or stop chronology, actual displayed quote or funding is embedded in the metric. The comparison disregards the 577 ten-minute-priceable clocks without enough early price data. A second rational calculation from the source OHLCV matched the common-direction counts in each period.

[Dataset and per-period comparison](deadline_flexibility.json) · [Replay](deadline_flexibility.py) · [Ten-minute benchmark](basket_surplus_room_readout.md)
