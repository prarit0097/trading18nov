# FMZ #5530 inverse Fisher RSI replay

The dated BTC publisher example was recovered from official Binance archives and the FMZ chart. A prewarmed daily strategy reproduces all 368 readable daily signed position samples and 133 unit fill legs. Applying a 0.001 USDT adverse simulator quote adjustment per fill and 0.01% commission gives the exact published closeout P&L of 5,072.968 USDT, all-fill charges of 353.7891601 USDT, and final margin of 3,662.1901 USDT. An older archived 36,672.00 USDT quote also explains the published 50.099 USDT position P&L. The original funding attribution and 4,249.329682961004 USDT estimated return calculation remain unresolved. [FMZ chart](https://www.fmz.com/upload/asset/16880deee5b6151bec0.png) · [FMZ order modeling docs](https://www.fmz.com/user-guide/backtesting-system/backtest-modes-and-order-matching)

## Comparable net results

1d decision bars use the stored 5-period RSI, one-period smoothing, the Fisher transform and the FMZ article's stated +0.8 / −0.8 thresholds. A second diagnostic uses the code's Boolean short condition explicitly converted to 1 or 0. Both yield identical BTC and ETH orders with the selected 30-day prewarm. The 11–44-day prewarm range also reproduces the same scoped signal paths. Literal legacy host coercion remains unresolved outside this dated result. [FMZ article](https://www.fmz.com/lang/en/strategy/432783) · [Original TradingView script](https://www.tradingview.com/script/UfLWnWQ6-Inverse-Fisher-RSI-MTF2/)

| Market | Closed trades | Net win rate | Gross P&L USDT | Fees USDT | Funding USDT | Net P&L USDT | Closed drawdown / seed |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| BTCUSDT | 66 | 27.27% | 5,073.10 | 1,750.63 | −531.27 | 2,791.20 | 19.65% |
| ETHUSDT | 77 | 20.78% | −1,032.21 | 129.87 | −36.81 | −1,198.90 | 3.15% |

The workbook uses modeled next-open fills, 0.05% taker fees per side and actual archive funding rates. The earliest rate rows lack API settlement prices. The checksummed Binance hourly mark open is the modeled proxy for those charges. The test retains one open lot per market and reports terminal marked P&L separately. BTC net is 1,033.90 USDT at 5 bp adverse slippage per leg and −695.92 USDT at a one-hour fill delay. [Binance fee model](https://www.binance.com/en-AU/support/faq/detail/360033544231) · [Historical rates](https://developers.binance.com/docs/derivatives/usds-margined-futures/market-data/rest-api/Get-Funding-Rate-History)

## Reproduction

Use Python with Pillow, the referenced Binance 1h trade archives, the pinned publisher Markdown/PNG and the local Pine Compat runtime. The default trade archive and runtime paths are existing campaign caches. The environment variables `FMZ5530_HOURLY_ARCHIVES` and `FMZ5530_PINE_RUNTIME` override them. Run from this artifact directory.

```powershell
python -B fetch_fmz5530_r88.py
python -B replay_fmz5530_r88.py
python -B digitize_fmz5530_r88.py
python -B verify_fmz5530_pine_r88.py
python -B assemble_fmz5530_report_r88.py
```

The public fetch script verifies 28 mark archives against the exchange checksums, including two daily gap patches. The Decimal replay and independent Pine broker reconcile signed orders, 143 closed positions, all fees, independently joined funding and 17,808 hourly marked-equity points. Eight causal prefixes on each market verify the signal and fill clocks. The evidence lists all URLs, hashes and assumptions.
