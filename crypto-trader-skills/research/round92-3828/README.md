# FMZ #3828 Multi-Factor Regression and Dynamic Price Band

The FMZ chart names both the lower-case trading `swap` and the upper-case `SWAP` reference as Binance BTC perpetual. Feeding the same hourly BTC close into the source factor matches all 338 measured price-band pixels within two pixels. The regression uses several marginal coefficients. The source's narrative calls one factor BTC dominance, while the recovered chart supports the same-contract close. [Pinned FMZ publication](https://www.fmz.com/strategy/478722) · [Author chart](https://www.fmz.com/upload/asset/17a976a8997f5e784bb.png)

| Market | Closed | Net wins | Gross USDT | Fees USDT | Funding USDT | Net USDT | Closed drawdown / initial |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| BTCUSDT recovered profile | 2 | 1 of 2 | 1,162.97 | 123.37 | +112.03 | +1,151.63 | 7.902% |
| ETHUSDT same-contract transfer | 1 | 0 of 1 | −3,381.90 | 58.98 | −9.70 | −3,450.58 | 6.901% |

The reconstructed native BTC four fills reproduce gross P&L and commission exactly. Rebuilding venue funding from actual settlement rates and marks leaves a 0.05830 USDT gap to the author’s estimated return. BTC peak-relative drawdown is 7.17015%, which rounds to the native 7.170%. The workbook expresses drawdown as a fraction of the initial 49,999 USDT.

The hourly simulator prices exits at the triggering synthetic high or low tick, with the side quote adjustment already included. The official one-minute price tape distinguishes this from an immediate venue stop. The BTC long initially crossed its threshold at 11:34 UTC and the modeled low occurred at 11:40. A 0.05% commission run is recorded separately. The sample covers two BTC and one ETH closed trades. [FMZ simulated matching](https://www.fmz.com/user-guide/backtesting-system/backtest-modes-and-order-matching) · [Binance historical funding](https://developers.binance.com/docs/derivatives/usds-margined-futures/market-data/rest-api/Get-Funding-Rate-History)

## Reproduction

Use the pinned FMZ Markdown and image, publisher page capture, public Binance hourly and minute ZIPs with checksums, and funding receipts listed in the evidence. The default archive and Pine paths use the campaign caches. Set `FMZ3828_HOURLY_ARCHIVES` and `FMZ3828_PINE_RUNTIME` for a different cache. Python and Pillow are required.

```powershell
python -B probe_fmz3828_r92.py
python -B digitize_fmz3828_r92.py
python -B replay_fmz3828_r92.py
python -B assemble_fmz3828_r92.py
```

The independent Decimal model checks every jointly available regression and RSI row against the Pine engine. It checks all six modeled fills against official minute archives and independently joins funding by position interval.
