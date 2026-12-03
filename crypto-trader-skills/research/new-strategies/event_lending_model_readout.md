# Confirmed Aave liquidations and four-coin Delta trades

Five distinct UTC entry minutes qualified across September and October 2026, and none passed the portfolio requirements on either Delta venue. The smallest observable four-coin, 5× margin requirement was $116.18 before fees. The account's modeled margin budget was $109.44 (80% of $136.80). The observed sample cannot estimate whether shorting after the lending signal pays for its costs.

| Month | All pool liquidation logs in retrieved range | Matching confirmed WETH/USDC or WETH/USDT events in month | Threshold crossings | Unique tradable minutes | Offer dates | Funding exclusions | Demo settlements | Production settlements |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| September | 140 | 31 | 1 | 1 | 1 | 0 | 0 | 0 |
| October | 201 | 84 | 4 | 4 | 3 | 0 | 0 | 0 |

### Why each offered basket abstained

The table uses each venue's own prior active trade close for three contracts each of BTC, ETH, SOL and XRP. The displayed minimum reserves the notional divided by five, before fee buffers, risk checks or tick adjustments. Four testnet offers and all five production offers already exceeded the $109.44 cap at this step. On October 15 the testnet had no prior SOL trade candle, so the portfolio could not establish its planning inputs.

| Entry UTC in 2026 | Demo minimum margin | Production minimum margin |
|---|---:|---:|
| Sep 2 09:38 | $119.92200 | $120.19338 |
| Oct 8 15:24 | $130.91520 | $130.46652 |
| Oct 15 02:28 | Missing prior SOL candle | $124.65408 |
| Oct 30 00:23 | $117.07110 | $116.17554 |
| Oct 30 01:35 | $117.51690 | $116.79816 |

The four-short candidate and four-long control shared every offer and faced separate direction-aware risk checks. Independently funding each offer or carrying cash chronologically produced the same decisions. Across both months and venues there were zero entered baskets, settled baskets, matched control outcomes or active trading dates. The simulated accounts retained their initial $136.80, with $0 terminal change and $0 drawdown. Trade gross P&L, actual fees/drag, net P&L, stress P&L and win rates have no settlement denominator. Historical mark-price changes without an admissible trade cannot establish a return.

### Verification and use

Two complete months, 61 UTC calendar days, contributed four distinct signal dates. The analysis evaluated 80 official public candle responses, with one trade and one mark series per coin. Of 480 requested stream-minute observations per venue, production returned 480 and testnet 479. The independent checker compared cached response bytes and SHA-256 hashes, exact requested timestamps, per-symbol volumes, minimum margin, leg and portfolio statuses, and same-clock comparisons. Contract terms and modeled cash limits come from the project's frozen product snapshot. Historical candles cannot establish book depth or real fills. No order was placed.

Reproduce offline using `python -B event_lending_model.py` and `python -B event_lending_model_checks.py`. Pass `--raw` to the checker to additionally verify the original public response cache. The portable market archive has SHA-256 `53212b1fa6c279121dfafdc1385303701252ce92c563bd7567bc0385e9b05da6`, and the result archive has SHA-256 `d7220918498946850302ed88a1c233619f5d3fe44c4949b7e63fc95b35379fe0`.
