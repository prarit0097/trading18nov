# Repricing the 71 frozen altcoin signals on Delta India production

On the same 71 signals, the public production market provided enough trade data to price 42 complete four-coin baskets. Ten of the 42 earned money after costs (23.8%). The combined modeled result was **+$1.56 gross, −$22.98 after costs and −$35.26 at stressed costs**. Both periods lost money after costs. The demo strategy stays unqualified. These are conditional historical simulations of formerly observed signals. No account placed orders. [Original demo evidence](alt_anchor_readout.md) · [Frozen transfer design](alt_public_protocol.md)

| Independent opportunity with $136.80 starting cash | March 16–29, 2026 | November 11–24, 2026 |
|---|---:|---:|
| Frozen signals | 38 | 33 |
| Inactive prior trade minute on one or more coins | 7 | 3 |
| Less than three reported contracts at one or more entry minutes | 8 | 4 |
| Accepted entry with an unknown four-coin exit | 3 | 4 |
| Complete production baskets | 20 | 22 |
| Positive after costs | 3/20 (15.0%) | 7/22 (31.8%) |
| Gross | −$5.14980 | +$6.70980 |
| Fees and additional execution allowance | $8.60018 and $4.37297 | $7.67089 and $3.90045 |
| Base net | **−$18.12296** | **−$4.86154** |
| Net with 1.5× costs | −$24.60953 | −$10.64720 |
| Complete demo baskets on the same signals | 0 | 1 |

Some comparison-direction exits also lacked sufficient trade volume. Among the 19 jointly priced March observations the candidate returned −$14.57, always-long −$13.69 and reversed −$10.77. Across 21 comparable November observations these were −$7.58, −$5.47 and −$15.17, respectively. The same candidate time and admissions are used for both controls. Across all signals, the production ten-minute mark comparison yielded −$30.74 in March (6/38 positive) and −$9.77 in November (11/33); the original same-clock demo marks yielded −$29.34 and −$9.65. The one common fully priced trade-candle basket was the November 14 15:20 UTC short, +$1.03717 demo and +$0.35896 production. [Individual clocks, legs and controls](alt_public_results.json)

In the chronological account replay, March had seven complete closes before suspension (3 wins, +$0.51660 total, $3.17358 observed close-to-close drawdown). November had one close before suspension (a $0.34027 loss and $0.34027 observed drawdown). The first unresolved entries were March 19 at 16:05 UTC and November 11 at 23:35 UTC. On both dates DOGE lacked an active deadline trade. The remaining 23 and 29 signal times were therefore suspended. Both accounts have unknown terminal P&L and drawdown. The independent opportunity table resets capital per signal to measure data availability and directional economics across all dates.

**What was priced.** The public India production API confirmed vanilla USD-quoted and USD-settled perpetuals. Contract multipliers and tick sizes matched the demo metadata for ETH (0.01 and 0.05), SOL (1 and 0.0001), XRP (1 and 0.0001), and DOGE (100 and 0.000001). Three contracts represented 0.03 ETH, 3 SOL, 3 XRP and 300 DOGE. Four contemporaneous product-definition responses at collection and 184 unauthenticated historical candle responses identify the inputs. All four products launched in 2024. The exchange's current definitions cannot independently establish that terms and fees were identical on every historical date. Candle volume is a whole-minute check: it does not show the depth available at the exact opening price. No hourly funding boundary occurred during a study holding interval. [Public market data and product receipts](alt_public_inputs.json.gz) · [Delta historical candles](https://docs.delta.exchange/#get-historical-ohlc-candles)

An independent implementation reproduced the clock, direction, mark movement, admissible leverage and protected prices using the source receipts. It checked 708 candidate/control leg decisions across both accounting views, including missing exits, and reconciled fees, stressed results and drawdown. The 708 decisions repeat shared market paths; the largest independently priced candidate sample is 42 baskets. [Verification](alt_public_verify.py)
