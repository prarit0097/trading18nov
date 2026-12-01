# FMZ #4699 hourly-close replay

The chart-evidenced BTC profile uses the current hourly Binance contract close as the input to the published 20-hour mean and 30-hour deviation bands. It matches all 10 readable native trade markers and all 10 completed BTC positions' aggregate gross P&L. The separate exact `USI:PCC` historical profile remains unresolved because its October 2023 availability to a continuous crypto chart is unknown. [FMZ strategy](https://www.fmz.com/strategy/430668) · [Publisher chart](https://www.fmz.com/upload/asset/124add98502a6f7844f.png)

| Market | Closed | Net win rate | Gross USDT | Fees USDT | Funding USDT | Net USDT | Closed drawdown from initial seed |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| BTCUSDT | 10 | 70% | 1,373.01 | 20.11 | −4.15 | 1,348.75 | 0.510% |
| ETHUSDT transfer | 8 | 50% | 890.14 | 16.09 | −15.19 | 858.87 | 0.238% |

The simulation uses the archived 1-hour candle openings, a 0.001 USDT adverse simulator quote offset and 0.01% commission per leg. The separate 15-minute market files match all opening quotes. Binance archived mark prices supply the funding price proxy when the venue rate API leaves the historical mark field empty. An independent interval join reconciles funding. The 0.05% taker sensitivity gives 1,268.30 USDT BTC net and 794.52 USDT ETH net. [FMZ simulator matching](https://www.fmz.com/user-guide/backtesting-system/backtest-modes-and-order-matching) · [Binance funding data](https://developers.binance.com/docs/derivatives/usds-margined-futures/market-data/rest-api/Get-Funding-Rate-History)

BTC's tenth close precedes a final open long of 0.293 BTC. Deducting its entry fee, funding and modeled frozen margin reconciles the publisher's displayed free balance of 50,349.4 USDT. The summary table separately shows 20 counted legs and zero margin. The open lot is retained separately in this replay. The modeled closed return differs from the author's estimated return by about 0.0021 USDT. ETH ends flat.

## Reproduction

Use the pinned Pine source and the referenced public Binance rate/candle archives, including the recorded checksums. The original Round 83 marker JSON is an input. The defaults point to the existing campaign caches. Set `FMZ4699_HOURLY_ARCHIVES`, `FMZ4699_QUARTER_ARCHIVES`, `FMZ4699_MARK_ARCHIVES` and `FMZ4699_PINE_RUNTIME` to override those paths.

```powershell
python -B replay_fmz4699_fallback_r91.py
python -B assemble_4699_fallback_r91.py
```

The independent Decimal state machine and Pine broker match every modeled order time, size and signal. Eight clipped-history runs on each market verify prior decisions. Closed drawdown and hourly marked drawdown use separate equity paths.
