# Does spot buying lead when perpetual traders sell?

Across 2,208 hourly observations in May, September and October 2026, every scheduled clock had all three input bars. Spot BTC buying and USD-M BTC selling (or the opposite pairing) cleared their separate minimum thresholds 322 times. Spot ETH confirmed 165 of those. The BTC spot price moved in the predicted direction in 82. None of those 82 spot moves reached the rule's required 17.8 basis points. The registered strategy therefore offered zero baskets. Its after-cost win rate is undefined on both Delta venues. No account order was submitted. [Frozen rule](spot_futures_flow_protocol.md) · [Implementation](spot_futures_flow.py)

| Month | Clocks | Opposing taker flows | ETH confirmed | BTC price agreed | Passed size condition | Diagnostic gross wins | Diagnostic net wins | Diagnostic mean net, bp |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| May, descriptive | 744 | 92 | 40 | 22 | 0 | 12/22 | 0/22 | −20.91 |
| September | 720 | 106 | 53 | 26 | 0 | 8/26 | 0/26 | −22.83 |
| October | 744 | 124 | 72 | 34 | 0 | 17/34 | 4/34 | −15.08 |

The last three columns answer a follow-up question prompted by the zero count. They score **every** direction-confirmed clock before the size condition, with a ten-minute equal-notional Binance futures markout on BTC, ETH, SOL and XRP. Entry and exit use the opens at the designated clocks. The estimate charges 5.9 bp commission and 3 bp execution allowance per side on that side's notional. At 1.5 times those costs the average return was −29.81, −31.73 and −23.98 bp in month order. This retrospective diagnostic uses its own denominator, no margin gate or daily-first rule, and gives no Delta fill history. It explains why lowering the threshold currently lacks support.

The portable evidence contains each aligned signal input and each diagnostic price pair. A separate implementation recomputed all Boolean gates and each daily admission, checked all source bars against the original Binance archives, and verified no Delta replay reported an admitted basket. The source spot and futures clocks used microsecond and millisecond timestamps respectively. Reproduce the archive checks with `python -B spot_futures_flow_checks.py --raw` and portable results with the same command without the flag. [Checker](spot_futures_flow_checks.py) · [Diagnostic prices and source hashes](spot_futures_flow_audit.json.gz)
