# Did incomplete paths hide a better five-minute exit?

**Both fixed exit times still lost money on both venues.** The original study required every intervening minute to be priceable and compared 493 complete paths. This retrospective sensitivity finds 102 additional opportunities where both venues showed the requested three contracts at entry, minute five and minute ten. They cover the same 12 UTC dates. Combining them gives 595 directly comparable outcomes. In the 102 additional cases alone, holding ten minutes reduced losses slightly on both venues. [Original registration](census_exit_room_protocol.md) · [Original complete-path result](census_exit_room_readout.md)

| Endpoint-matched opportunities | Exit | Demo net / stressed net | Production net / stressed net | Demo / production net winners |
|---|---:|---:|---:|---:|
| Additional 102 | 5 min | −$8.69 / −$15.21 | −$10.23 / −$16.74 | 16 / 17 |
| Additional 102 | 10 min | −$7.54 / −$14.05 | −$9.12 / −$15.63 | 22 / 22 |
| All 595 | 5 min | −$124.21 / −$186.98 | −$125.79 / −$188.56 | 97 / 93 |
| All 595 | 10 min | −$130.72 / −$193.48 | −$128.69 / −$191.45 | 138 / 139 |

Among the 622 originally signed, risk-admitted opportunities with a priceable ten-minute endpoint on both venues, 129 had at least one unpriceable interim minute. That leaves 27 outside the expanded paired five-minute comparison. The additional 102 rows, their usable minutes, signed sides, individually calculated gross, fee, execution allowance, base and stressed net amounts are in the portable evidence. The base model charges 5.9 bp commission and 3 bp execution allowance each side; stress increases both by 50%. Cohort results sum stand-alone, potentially overlapping opportunities. They do not describe one funded account or observed fills. [Endpoint evidence](census_exit_missing_results.json.gz)

**What can be established for the remaining interim minutes?** Of the 129 incomplete paths, 22 had an observable earlier minute (one to nine) at which both venues' same-direction returns cleared stressed costs. Ten of those 22 had failed at the original ten-minute deadline. Added to the original 85 and 32, respectively, this gives **107/622 with an observed earlier joint gain and 42/622 where the earlier joint gain disappeared by the deadline**. Choosing that minute after observing the path uses hindsight. No entry or exit forecast was involved.

Only two more incomplete observations could conceivably qualify if every unavailable side were allowed an arbitrary favorable exit while every observed other-venue result stayed fixed. Those were ETH shorts at Unix UTC 1794605460 (minute five) and 1795977060 (minute seven). At the only possible minute for each, demo ETH candle volume was explicitly zero. Neither is priceable under the original three-contract rule. The “two” bound is conditional on the 622 matched-deadline opportunities, the same sign and same exact earlier minute on both venues, and the existing stressed hurdle. It says nothing about unobserved intra-minute quotes, differently timed exits, or the 114 original distinct clocks without a matched deadline.

The independent calculation uses rational arithmetic and validates the SHA-256 digests of the original signal and price archives against the registered study's saved result. Run `python -B census_exit_missing_check.py` to compare the recomputed evidence byte-for-byte with the published result. [Calculation](census_exit_missing_check.py) · [Source signals](openlot_census_results.json.gz) · [Source prices](openlot_census_prices.json.gz)
