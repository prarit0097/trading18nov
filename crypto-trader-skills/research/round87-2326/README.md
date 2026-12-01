# FMZ #2326 chart-clock breakout replay

The publisher screenshot fixes the BTC perpetual market, one-unit labels, 50,000 USDT starting value, and the UTC+08 display range. Archived Binance OHLC places the window at 2023-11-13 16:00 UTC through 2023-12-13 16:00 UTC, exclusive.

The red trace matches 223 of 223 observable current UTC daily-open interior values and all nine measurable UTC boundary segments. The hour-close green profile fits 221 of 247 visible samples. Several 370-minute merge candidates fit fewer than 70. A measurable disagreement at 2023-12-12 18:00 UTC and differences in native event cash keep the original 370-minute FMZ host unresolved. [Publisher page](https://www.fmz.com/lang/en/strategy/435488) · [Publisher chart](https://www.fmz.com/upload/asset/6314600bfe7988c227.png)

## Portable test

The test retains the author's active crossover/reversal rules and default candlestick rules for entries while flat. It uses the chart-supported daily-open/hourly-close profile and next-hour open market fills. One BTC is supported by visible order labels. One ETH is a transfer assumption. The model starts flat after one warmup signal bar. Each market has 720 scored observation hours, a 50,000 USDT seed, 0.05% per-side taker fees, and actual archived funding rates and marks. The baseline assumes no additional slippage. It leaves the last lot open and the unfillable boundary reversal unexecuted. [Binance fee model](https://www.binance.com/en-AU/support/faq/detail/360033544231) · [Historical funding specification](https://developers.binance.com/docs/derivatives/usds-margined-futures/market-data/rest-api/Get-Funding-Rate-History) · [TradingView order model](https://www.tradingview.com/pine-script-docs/concepts/strategies/)

| Market | Closed | Net wins | Gross USDT | Fees USDT | Funding USDT | Net USDT | Closed drawdown USDT | Closed drawdown / seed |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| BTCUSDT | 86 | 20 (23.26%) | 6,084.90 | 3,359.60 | −36.39 | 2,688.91 | 2,547.02 | 5.094% |
| ETHUSDT | 97 | 17 (17.53%) | 86.08 | 206.55 | −3.76 | −124.23 | 258.56 | 0.517% |

BTC net drops to 2,008.81 USDT at 1 bp additional adverse slippage per fill and to −679.39 USDT at 5 bp. At 5 minutes of modeled entry delay it is 2,427.82 USDT. ETH remains negative in all three checks. Marked end P&L including one open position is 2,144.98 USDT for BTC and −168.26 USDT for ETH. Peak-to-trough hourly equity drops are 3,900.80 and 301.64 USDT, respectively.

## Reproduction

Keep the pinned publisher Markdown, official PNG, API funding snapshots and exchange-checksummed 1h/5m Binance market archives listed in the evidence JSON. The exact publisher page HTML is retained for source audit. The default archive paths are the project caches used in Round 35 and earlier rounds. The Pine verifier uses the pinned local priced Pine Compat runtime, optionally supplied through the `FMZ2326_PINE_RUNTIME` environment variable.

From this artifact directory with Python and Pillow available:

```powershell
python -B digitize_fmz2326_r87.py
python -B replay_fmz2326_r87.py
python -B verify_fmz2326_pine_r87.py
python -B assemble_fmz2326_report_r87.py
```

The two independent replay engines reconcile every modeled order and signed closed lot, all fees, public funding and all 1,440 hourly equity values. Clipping the available history at eight distinct ends on each market produces identical decisions for each verified prefix. The full evidence includes market archives, score conventions, and sensitivity scenarios. Only the baseline chart-clock profile is in the workbook companion.
