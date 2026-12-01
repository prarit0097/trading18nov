# FMZ #1102 Bybit inverse grid replay

The unchanged strategy and published BTC settings ran against Bybit BTCUSD inverse perpetual data for June 1, 2022 from 00:10 to 00:55 UTC. The research account starts with 0.12 BTC and an inherited short of 1,475 USD contracts at $31,796, sized by the published target allocation formula. This replay uses a 1× collateral envelope. The original robot's launch portfolio and private fills are unavailable. [FMZ publisher](https://www.fmz.com/strategy/365406), [Bybit inverse contract P&L](https://www.bybit.com/en/help-center/article/Profit-Loss-calculations-Inverse-Contracts)

| Outcome | 100 ms primary |
|---|---:|
| Authored PostOnly orders | 16 |
| Modeled fill fragments / contracts | 8 / 35 |
| Filled short-reduction cohorts winning after allocated fees | 2 of 3 |
| Closed gross P&L | +0.000000540885430095 BTC |
| Closed net P&L | +0.000000493391498315 BTC |
| All simulated trading fees | 0.000000110012650698 BTC |
| Wallet realized P&L after all fees | +0.000000430872779398 BTC |
| Full marked equity change at cutoff | −0.000082087324506 BTC |
| Full marked drawdown | 0.3365% |
| Cutoff inventory / unfilled orders | −1,480 USD contracts / 2 |

The 50 and 200 ms cases share the same fills and outcomes. Each venue-side fill comes from a later signed trade beyond the resting limit and consumes at most its observed volume. The independent verifier checks order acceptance against the causal Level 2 book, cancellation clocks, source-matched trade capacity, inverse equity and proportional opening-fee allocations. The whole-window evidence includes 7,358 captured trades matched by ID, side, price, amount and UTC second to the official historical CSV. [Tardis Bybit data](https://docs.tardis.dev/historical-data-details/bybit), [Official trade archive](https://public.bybit.com/trading/BTCUSD/BTCUSD2022-06-01.csv.gz)

The source's grid display uses a 2.5 bps maker rebate. The simulated wallet charges 1 bp per filled maker order based on Bybit's published non-VIP March 2022 schedule. The archived derivative feed shows the next funding time was 08:00 UTC, outside this run. [Bybit's 2022 fee schedule](https://www.bybit.com/fr-FR/learn/bybit-vip/bybit-vip-trading-fees)

Run `stage1102.py` against the archive inputs listed in the canonical report. Then run the Windows AppContainer script `sandbox.ps1` with `replay1102.cjs`, first using `receipt1102.json.gz` and then `repeat1102.json.gz` as the argument. `verify1102.py` validates both deterministic receipts against the public inputs, and `workbook1102.py` emits the evidence and workbook rows.
