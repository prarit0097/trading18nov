# July–August ZigZag replay evidence

The weekly phase corroborated by the original FMZ chart is Thursday. The confirmed weekly calculation and its legacy sensitivity give the same July entry and August exit triggers. Every earlier day’s low stayed above its active sell stop. The standalone replay begins flat at the July 1 UTC rollover. [FMZ source](https://www.fmz.com/strategy/430572)

The 40 ms cut shows **1.149 BTC** on the entry ask and **0.470 BTC** on the exit bid, against **1.641 BTC** modeled size. The July aggregate-depth archive begins 358.901 seconds after the entry cut. The nearest August aggregate snapshot precedes the exit cut by 11.103 seconds and gives volumes by percentage band. To complete the modeled cycle we still need executable size and prices beyond the best quotes at the two cuts. [Binance historical archive](https://github.com/binance/binance-public-data)

Copy `protocol.md` to a scratch directory. Run `fetch2954_july.py SCRATCH`, then `match2954_july.py SCRATCH PRIOR_SCREEN_JSON`, and then `verify2954_july_depth.py SCRATCH`. The [prior daily screen](../round122-2954/round122-2954-first-day-screen.json) identifies the cohort. Run `verify2954_july_cohort.py PRIOR_SCREEN_SCRIPT PRIOR_DAILY_DATA OUTPUT_JSON` to verify inclusive daily trigger chronology. The compact reports preserve the raw input digests.
