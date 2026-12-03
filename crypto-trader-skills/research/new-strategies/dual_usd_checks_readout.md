# Independent dual-USD audit

The independent replay reproduced **1,440 decisions, eight proposals and zero executable admissions**. Coinbase USDT-USD reports dollars per USDT. Multiplying that price by Binance USDT per coin yields dollars per coin. The six calibration ratios use only prior closes. The seventh close forms the target, five minutes before decision time. The audit compared every stored input and every absence at the required timestamps against 110 original Coinbase pages and 22 original Binance/Delta market archives. [Verifier](dual_usd_checks.py)

| First reason reported | Nov 11–20 | Nov 22–Dec 1 |
|---|---:|---:|
| Inactive or absent latest Delta trade candle | 292 | 400 |
| Dollar targets disagree | 279 | 226 |
| Remaining move below basket hurdle | 146 | 89 |
| Proposal | 3 | 5 |

The first-reason convention understates how often a stale or absent trade candle coexisted with another veto. Counting every coin and allowing overlapping reasons gives 433 and 569 clocks with at least one inactive feature trade, respectively. All external references were present. Seven proposals lacked an active prior Delta trade minute at the execution step. On the eighth, the four-leg remaining projected move was **$3.0230** versus a **$1.4249** hurdle, but BTC had already crossed its target. The rule requires positive remaining room on every leg. No other candidate or execution was lost in the data extraction. [Clock and veto audit](dual_usd_checks_results.json)

| Conditional ten-minute mark estimate after modeled costs | Nov 11–20, 3 proposals | Nov 22–Dec 1, 5 proposals | Combined positive outcomes |
|---|---:|---:|---:|
| Original direction | −$3.9332 | −$4.7499 | 0 / 8 |
| Every leg reversed | −$1.8049 | −$3.3404 | 3 / 8 |
| All long | −$3.6474 | −$4.2848 | 2 / 8 |

The comparison uses mark opens at the decision and ten minutes later, with three-contract sizing and 8.9 bp on each side. Reversal and all-long both lost in aggregate in each period. Marks do not establish synchronized fills, stop/target execution or realized account P&L. Zero admitted trades leaves the executable win rate undefined.

Run `python -B dual_usd_checks.py` for the portable replay. Add `--sources` to compare both included and omitted timestamps with the originally downloaded market files in the research cache.
