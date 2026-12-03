# Lagged volatility and the minimum move needed to cover costs

The rule used only positive-volume production minute opens from t−12 through t−2 and fixed each market's threshold at its earlier-window 75th percentile. All 286 later-window clocks had the required feature. The threshold selected 25. Of these, 21 were priceable on demo and eight cleared stressed modeled costs with the best hindsight direction. Below the threshold, 41 of 207 priceable demo clocks cleared the same cost hurdle. The selected fraction was 38.1% versus 19.8%, but it includes only eight successful moves and conditions on priceability. Production showed a smaller difference, 6/25 (24.0%) versus 46/261 (17.6%).

| Coin | Selected clocks | Demo priced | Demo moves above stress | Follow last move net | Reverse net | Always long net |
|---|---:|---:|---:|---:|---:|---:|
| BTC | 10 | 10 | 3 | −$4.92 | −$1.46 | −$4.15 |
| ETH | 15 | 11 | 5 | −$0.54 | −$1.41 | −$2.06 |

The directional arms use identical three-contract clocks, fees and execution allowances. All arms also lost on the production reference and under the 1.5× cost stress. The threshold narrows the clock set, but the original direction rules do not recover positive after-cost results. These data have already been explored, and a future test must fix an independent directional feature and untouched evaluation block before collection. No order was placed. A second implementation using the same raw minute inputs reproduced both selected denominators and the stressed-room counts.

[Frozen design](census_vol_room_protocol.md) · [Complete results](census_vol_room_results.json) · [Replay](census_vol_room.py)
