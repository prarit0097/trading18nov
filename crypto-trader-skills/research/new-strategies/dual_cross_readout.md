# Did two spot cross rates offer an executable four-coin convergence trade?

Across 2,160 scheduled minutes per venue, the Delta production market produced **zero** four-leg spreads large enough to cover the predeclared stressed cost estimate. The demo market produced one price signal, then correctly abstained because the prior DOGEUSD trade candle was missing. No four-leg basket entered; realized and modeled trade win rates are unavailable.

The catalogue's relative-value backtests and the ledger's $21.81 commission on 209 closes motivated measuring a price discrepancy in recoverable dollars for the actual contract quantities. The test used the directly traded Binance DOGE/BTC and SOL/ETH crosses and each Delta venue's own DOGEUSD, BTCUSD, SOLUSD and ETHUSD. Signals used a full closed minute and waited another minute before hypothetical entry. A one-minute high/low range for each leg had to be completely disjoint from its direct spot cross range. The two opposing legs in each pair create different dollar exposures because the contract quantities are fixed.

| Period, 2026 | Venue | Scheduled | At least one spot cross inactive | Missing native trade bar | Native volume under 3 | Native / spot ranges overlap | Both ranges disjoint | Signals above cost | Largest conditional gain / stressed cost |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| July 11–20, initial | Demo | 720 | 635 | 2 | 71 | 11 | 1 | 0 | 3.63% |
| July 11–20 | Production | 720 | 635 | 2 | 39 | 41 | 3 | 0 | 4.11% |
| August 11–20, transfer | Demo | 720 | 645 | 5 | 69 | 0 | 1 | 1 | 233.85% |
| August 11–20 | Production | 720 | 645 | 0 | 35 | 29 | 11 | 0 | 10.89% |
| November 22–December 1, transfer | Demo | 720 | 643 | 4 | 64 | 4 | 5 | 0 | 82.08% |
| November 22–December 1 | Production | 720 | 643 | 0 | 26 | 48 | 3 | 0 | 8.21% |

Only 237 of the 2,160 common clocks had positive quote turnover for both external crosses. For the 17 production clocks with disjoint ranges, even the best conditional gain floor was only 10.89% of the cost hurdle. This floor assumes the external ratio stays fixed while both local legs move in favorable directions until the gap closes. A market can close the gap differently, remain dislocated, or move further away.

### The sole price signal

At **18:20 UTC on August 11**, the demo evidence implied long 300 DOGE, short 0.003 BTC, short 3 SOL and long 0.03 ETH. Conditional full-convergence gross was at least $3.166 under the stated assumptions, versus a $1.354 stressed round-trip cost bound. DOGE/BTC alone contributed $0.221 gross versus $0.566 stressed costs. SOL/ETH contributed $2.945 versus $0.788. The next required DOGEUSD prior trade minute was absent, so the planner had no executable admission. Candidate, reverse and always-long all abstained. The independently funded trials and the chronological accounts had zero entries, an unchanged $136.80 balance and zero drawdown; trade P&L and trade cost statistics have no settled denominator.

Four-coin mark opens supplied a price benchmark at entry and ten minutes later. The candidate showed +$0.520 gross and **−$0.371** net, including 5.9 bp fees and 3 bp execution allowance per side. Reverse was −$1.410 net; always-long was −$1.704. DOGE/BTC's absolute distance from the frozen external closing reference increased from 34.08 to 43.48 bp, and SOL/ETH's from 301.22 to 304.02 bp. Mark observations cannot establish fills, and the endpoint gaps are measured against the original external price. This sample gives no reason to promote the strategy.

### Verification

The public packs contain all minute decisions' external and venue inputs, source identities, conservative range tests and any subsequent venue observations. An independent checker rederived both cross-ratio inequalities using fractions, signed units, affordability and missingness, protected paths and mark benchmarks. It compared 60 official Binance spot ZIPs with their published checksums and 248 official Delta responses with their archived hashes. All 4,320 venue-clock classifications and both later periods passed. No real or demo account was accessed.

Replay with `python -B dual_cross.py` and `python -B dual_cross_checks.py`. Add `--raw` to the checker to audit original wire and ZIP files in scratch. Result SHA-256 is `fc20128f204574fecf276f1ed391f42dc5c2e7f12f3e2cf006ff9351b1e06fe9`. [Registered protocol](dual_cross_protocol.md) · [Underlying ledger and strategy catalogue audit](../workbook-analysis-2026-12-03.md) · [Binance archive field definitions](https://github.com/binance/binance-public-data)
