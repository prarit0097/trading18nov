# August pullback returns with one-minute protection

The original August screen selected 33 clocks. Two settled on both venues in the original five-minute model. This audit keeps precisely those two dates, product sizes, sides and original planning decisions, and changes the resolution of entry, mark-triggered protection and exit volume. It is a test of the historical pricing assumption on previously examined dates.

| Clock (UTC, 2026) | Venue | Candidate gross USD | After fees and drag USD | Stressed USD | All-long stressed USD | Reverse stressed USD |
|---|---|---:|---:|---:|---:|---:|
| Aug 18 14:45 | Production | -0.0300 | -0.8934 | -1.3251 | -1.3251 | -1.2651 |
| Aug 19 15:25 | Production | +5.0442 | +4.1290 | +3.6714 | +7.6184 | -12.7172 |
| Aug 18 14:45 | Demo | Unavailable | Unavailable | Unavailable | Unavailable | Unavailable |
| Aug 19 15:25 | Demo | +1.9626 | +1.0260 | +0.5577 | +4.4206 | -8.6667 |

Production produced one win in two baskets. The candidate earned $3.235625424 after modeled fees and execution drag, or $2.346338136 at stressed costs. The original five-minute model gave $6.53406327 and $5.645194905 respectively. Always-long earned $7.181971104 and $6.293356656 at the same two clocks. August 18 had the same direction in both arms. On August 19 the candidate sold ETH while the other three legs were long.

The August 18 demo SOL entry minute reported zero trade volume, so the required four-leg trade fails the volume check. On August 19 the one-minute protected demo result fell from the original stressed $7.208848158 to $0.557697264. Across both demo dates a two-trade total and win rate cannot be established. Minute-volume sufficiency still does not establish an actionable book, a fill, or private account state.

## What caused the change

With one-minute trade-open entry and exit, and protection disabled solely for comparison, the August 19 deadline-only stressed result is $4.0702063275 on demo and $3.7933716765 on production. On demo BTC and XRP reached targets and ETH and SOL reached stops in the protected model. On production BTC and SOL reached targets, ETH reached its stop and XRP reached its deadline. The August 18 production position reached all four deadlines. The registered stop is 1%, the target is 2% and the maximum hold is ten minutes. The next eligible opening minute is used after a completed mark-bar trigger, with adverse precedence and favorable target caps. The model uses three contracts per coin, 5.9 basis points of fees and 3 basis points of additional execution drag per side. Stress multiplies both costs by 1.5. The original planning and affordability gates were held fixed. This conditional audit supplies two reused production observations and one evaluable demo observation.

## Reproduction

Run `python -B pullback_minute_check.py` in this directory. The verifier reads the two original selection times, both venues, all three orientations and each leg. Use `python -B pullback_minute_check.py --raw` with the original production response cache to verify all 16 full public HTTP bodies against their published SHA-256 digests and regenerate their exact window projections in memory. Demo replay reads 16 page projections directly from two previously published demo packs with the underlying URLs and response hashes. The original demo HTTP bodies were not independently reread. Native mark records can have absent volume, which the clipped production summary represents as zero. The replay preserves the raw production values and guards against using mark volume as traded volume.

The table rounds dollars for readability. The recorded decimal values, individual trigger times, fees, drag and side controls are stored in `pullback_minute_results.json.gz`. The lossless portable minute slices are in `pullback_minute_evidence.json.gz`. Both refer only to historical public data.
