# Does a recently republished top-of-book quote change the result?

Four five-minute decision times had a usable four-coin basket at entry and exactly ten minutes later. Even choosing the best of all 16 long/short combinations after seeing the exit, all four lost money after crossing the spread and paying the modeled taker fee. The earlier three-second last-update rule admitted one of these four.

| UTC on 2 December 2026 | Best net USD after fees |
| --- | ---: |
| 19:30 to 19:40 | −0.43544 |
| 19:35 to 19:45 | −0.52255 |
| 19:40 to 19:50 | −0.28420 |
| 19:45 to 19:55 | −0.31276 |

Delta documents a regular L1 publication interval of 100 milliseconds and a maximum of five seconds when data stays unchanged. The test used 99,658 native L1 frames from the same nine sealed chunks as the original audit. Each decision required a message both published and locally received in the preceding three seconds. A book update between three and fifteen seconds old qualified only if two consecutive, distinct, recent publications showed identical prices and quantities on both sides. The test also checked for future or regressing timestamps, subscription interruptions, and depth for three contracts per symbol. [Delta L1 channel](https://docs.delta.exchange/#ob_l1)

| Decision schedule | Funding-clear 10-minute pairs, strict | With confirmed republications | Maximum disjoint periods with confirmations |
| --- | ---: | ---: | ---: |
| Every five minutes | 1 | 4 | 2 |
| Every ten minutes | 0 | 2 | 2 |
| Every second | 328 | 1,295 | 3 |

The added 967 one-second pairs had a slightly more favorable price distribution. The best direction combination was profitable on 109 of them, compared with 25 of the 328 original pairs. The average best-combination net result was −$0.2951 on the added clocks and −$0.3236 on the original clocks. Selling all four assets lost after costs on every clock in either group. The cash and risk model admitted all 1,295 pairs at 5× leverage and $136.80 model capital.

For an always-long basket, the average sum of adverse per-leg midpoint moves from entry to deadline was $0.0453 on the added clocks and $0.0479 on the original ones. This measures endpoint price movement. Determining adverse selection on executed orders would require linked account fills. All observations came from one short session, and nearby start times share most of the same market movement.

The JSON records all 16 patterns, the strict and expanded results on the same native tape, and the eight bid/ask observations for each reported five-minute pair. The assumed taker fee is 0.059% per side. Funding-hour crossings were excluded. The comparison uses displayed size and excludes additional order latency and market impact. [Detailed evidence](executable_heartbeat.json)
