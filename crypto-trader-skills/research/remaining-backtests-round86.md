# Remaining strategy backtests, round 86

Three strategies gained scored historical scopes and one pending case gained verified older-revision evidence. Of the original 785 cases, **430 have tested scopes, 304 have documented exclusions, and 51 remain pending**. The workbook gained six result rows and now includes 5,782 tested catalogue entries.

## Tested scopes

- **#3952, FMZ multi-indicator strategy.** The source author's accepted timing uses the two prior confirmed daily closes. The replay applies that timing to the FMZ version and keeps its existing flat exits. It checks decisions across 360 bars and all eight modeled orders against signed prints. BTC closed two trades and ETH closed one. One short remained open in each. [Evidence and reproduction](round86-3952/README.md)
- **#4774, FMZ Extremum.** The portable replay uses the original chart's Thursday weekly clock, an explicitly enabled short side, six-hour decisions and a 30-minute execution magnifier. Both compiler backends and repeated receipt digests agree. The independent ledger verifies archived stops, prices, commissions and funding. Both markets finish flat. The original hosted run's input values and fill sequence remain unreproduced. [Evidence and reproduction](round86-4774/README.md)
- **#4831, FMZ liquidity and risk.** The publisher screenshot verifies 50,000 USDT initial equity, 10× leverage and the terminal UTC+08 clock. The portable replay preserves the conditional short calculation, verifies 639 modeled fills and settles 620 FIFO lots. It leaves one marked short in both markets. BTC becomes profitable before funding in the 0.03% fee sensitivity, so the sign depends on the fee assumption. [Evidence and reproduction](round86-4831/README.md)

| Scope | Net wins / closes | Gross P&L | Fees | After fees | Funding | Net P&L | Closed net drawdown |
|---|---:|---:|---:|---:|---:|---:|---:|
| #3952 BTCUSDT | 1 / 2 | 79.20 | 53.32 | 25.89 | +4.48 | 30.37 | 248.58 |
| #3952 ETHUSDT | 1 / 1 | 9.82 | 1.64 | 8.18 | +0.03 | 8.21 | 0.00 |
| #4774 BTCUSDT | 2 / 7 | −1,580.41 | 404.29 | −1,984.70 | −0.24 | −1,984.95 | 2,750.02 |
| #4774 ETHUSDT | 0 / 5 | −2,894.29 | 286.32 | −3,180.62 | −5.62 | −3,186.23 | 3,186.23 |
| #4831 BTCUSDT | 118 / 314 | 11,318.20 | 15,526.49 | −4,208.29 | +19.73 | −4,188.56 | 11,922.35 |
| #4831 ETHUSDT | 130 / 306 | 27,711.40 | 17,202.42 | 10,508.98 | −33.68 | 10,475.30 | 15,762.96 |

Amounts are in USDT. The evidence reports the time windows, fill clocks and any separate marked positions. Funding and venue execution are modeled from public market inputs.

## Pending scope

- **#5462, FMZ trend martingale grid.** A February 2022 revision of the same publication completes source-directed BTC and ETH cycles. With simulated transport latency it records net +3.35506784 USDT and +0.934737236 USDT respectively. The catalogued July revision uses a different first-order path that requires the undefined lowercase `uuid` helper. The older revision evidence leaves the July catalogue case pending. [Evidence and reproduction](round86-5462/reproduce5462.md)

## Verification

The [coverage audit](remaining-backtest-round86-coverage.json) accounts for all 54 cases pending at the start of the round. The project suite passed 342 tests and 89 subtests. Both Delta Demo entry holds were present.
