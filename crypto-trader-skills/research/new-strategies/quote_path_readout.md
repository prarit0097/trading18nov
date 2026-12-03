# Did a better exit time offer a profitable four-coin basket on the live tape?

Of three registered entry times, two showed enough timely depth for three contracts on every coin under the feed-relative clock test. Across those two entries there were 540 complete whole-second exit snapshots. Even with hindsight, none of the 16 possible direction combinations could cover the quoted spread, fees and assumed execution costs at any observable exit second. This result holds on these recorded samples. Prices at missing seconds, prices between samples and actual fills remain unknown. [Rules frozen before the third outcome finished](quote_path_protocol.md) · [All 16 directions](quote_path_results.json)

| Entry UTC, December 3 | Available exit seconds / 600 | Entry depth for four coins | Best modeled net at any observable exit | Best modeled net at 10 minutes |
|---|---:|---|---:|---:|
| 03:15 |285|Yes|−$0.1873|−$0.6579|
| 03:30 |269|Incomplete|Unknown|Unknown|
| 03:45 |255|Yes|−$0.0291|−$0.4990|

At 1.5 times modeled fees and execution drag, the best cases were −$0.5848 and −$0.4269 respectively. All 16 directions at both measurable entries met the fixed modeled margin and planned-risk check. These are public book sensitivities. Each leg uses its first receipt in the one-second window; prices can change between legs. A second check requiring exchange publication no later than local receipt had zero usable four-coin entries and no measured P&L. The scorer also verified the maximum across all 16 combinations independently by calculating the best attainable side for each individual leg. [Source-checked quote data](quote_path_inputs.json.gz) · [Scoring and risk checks](quote_path.py)

The original depth-replenishment signal returned no proposal on all three clocks. Its finite native tape ended on its registered deadline at 03:55:04 UTC with 22,036 records. The two eligible research entries in the table are hypothetical controls. There were no private orders or realized results in this study. [Original decision results](depth_replenishment_final_results.json)
