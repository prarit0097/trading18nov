# BTC and ETH options volatility as a four-coin entry filter

**The frozen strategy produced no entries in 480 hourly decisions.** The highest ten-minute implied move that both assets cleared together was 26.53 basis points. The rule required more than 26.70 bp, equivalent to annualized DVOL above 61.2123 for each asset. Keep this version out of the demo loop. [Every scheduled decision](option_impulse_results.json)

| Historical period, UTC | Decisions | Missing volatility pair | Both indices failed to rise together | Both rising, below required move | Largest shared 10-minute implied move | Entries |
|---|---:|---:|---:|---:|---:|---:|
| Nov 11–20, 2026 | 240 | 2 | 158 | 80 | 23.67 bp | 0 |
| Nov 22–Dec 1, 2026 | 240 | 0 | 168 | 72 | 26.53 bp | 0 |

At five minutes past the hour, both assets had to show rising implied volatility and enough expected movement to clear stressed costs. Only after those conditions passed could momentum select a direction using closed Binance candles. A separate calculation checked each hour against the annualized threshold directly and also found zero qualifying clocks. The scheduled momentum, Delta entry, stop, deadline, margin, and daily loss checks therefore had zero admissions. The same-clock reversed and always-long controls also had zero opportunities. Win rate, drawdown on settled trades, and gross, net and stressed trade P&L are unmeasured. [Frozen protocol](option_impulse_protocol.md)

The first period supplied 240 of the 241 required hourly candles per asset. A second, narrower query confirmed that both series omitted Nov 20 at 20:00 UTC while supplying the two hourly neighbors on either side. This affected the decisions at 21:05 and 22:05 UTC. The second period supplied all 241 candles per asset. Deribit's index represents the options market's annualized 30-day volatility expectation. The ten-minute conversion is a modeling assumption. It does not identify actual dealer hedges or guarantee a directional return. [Independent gap responses](option_impulse_gap_check.json) · [Deribit index methodology](https://insights.deribit.com/exchange-updates/dvol-deribit-implied-volatility-index/)

Run `python -B option_impulse.py` in this directory for an offline replay. The portable archive contains the four raw Deribit responses, the decision windows from the hash-verified Binance minute archive, the source-manifest entries for the Delta and Binance inputs, and the contract specifications. Both research periods had been used for other strategy families; this result is historical. [Portable evidence](option_impulse_evidence.json.gz) · [Replay](option_impulse.py)
