# FMZ #5004 author lineage and native BTC fill diagnostics

The pinned FMZ strategy is adapted from CraZy_HuT's HatiKO Envelopes 1.0, published January 26, 2020. Comparing the Pine v4 bodies, only the FMZ assignment setting initial capital to 50,000 differs. The original declaration still uses 10. The public FMZ backtest independently shows 50,000 free USDT at the start. The more recent author revisions use different bodies. [Original author and revisions](https://www.tradingview.com/script/QVIOQozI-hatiko-envelopes/) · [FMZ publisher](https://www.fmz.com/strategy/433004)

## Verified native evidence

- The public native run used Binance BTC/USDT perpetual, one-hour strategy bars and 15-minute simulator bars. The chart's last hourly OHLC matches uniquely in the Binance archive and puts the screenshot's clock at UTC+8. The reconstructed archived window is 2023-10-22 16:00 UTC through 2023-11-21 16:00 UTC, end exclusive.
- The publisher shows 12 execution records, a flat endpoint, 5,011.383378 USDT closeout P&L, 61.527256335 USDT commissions and 4,974.058842336002 USDT estimated return. The difference of +24.2027206710025 USDT after subtracting reported commissions remains unattributed in the native account.
- Exact RGB extraction locates four daily aggregate activity bars at Oct 24, Nov 9, Nov 10 and Nov 15 on the chart date axis. The first settled P&L plateau is approximately 200–300 USDT. The native dated position, order, and P&L ledger remains unavailable.
- All six rendered envelope levels corroborate the rounded three-hour OHLC4 mean and first onward plot clock. Approximately 94.82% of 7,800 pixel predictions in the best integer-hour phase are within three pixels of a corresponding colored envelope line. The adjacent phase also matches reasonably well, so the raster alone cannot time orders.
- The paired monthly files and Binance funding-history endpoint independently report the same 90 settlement rates per asset. The REST response carries direct mark values for 64 of the 90 timestamps for each market. The modeled income calculations use the separately checksummed hourly marks.

[Exact native chart](https://www.fmz.com/upload/asset/13ab3fc99751525f15f.png) · [Binance archives](https://data.binance.vision/) · [Binance funding history](https://developers.binance.com/docs/derivatives/usds-margined-futures/market-data/rest-api/Get-Funding-Rate-History)

## Reproducible modeled diagnostics

An offline evaluator reads completed hourly data and independently synthesizes each quarter-hour path using the documented FMZ interpolation. It holds the original default SMA span and grid directions fixed while testing how resting fills and repeated exit IDs behave. The model uses a one-basis-point fee and a 0.001 base lot floor as explicit diagnostic assumptions. These diagnostics do not establish actual fill prices or native fee rates. [FMZ synthetic tick description](https://www.fmz.com/bbs-topic/9127) · [FMZ order matching](https://www.fmz.com/user-guide/backtesting-system/backtest-modes-and-order-matching)

| BTC modeled execution | Closed lots | Gross price P&L | Fees | Modeled funding | After costs and funding |
|---|---:|---:|---:|---:|---:|
| Resting limit price, linked exit per entry | 6 | 1,018.1968 | 60.064956 | +14.744641 | 972.876485 |
| Synthetic quote improvement on entries and exits | 6 | 5,066.1568 | 62.093830 | +14.744641 | 5,018.807611 |
| Synthetic quote improvement and final active exit-ID attachment | 6 | 5,436.4376 | 61.776982 | +24.278222 | 5,398.938841 |

The third branch matches the direction of the split Nov 9–10 volume distribution better than the second and produces carry near the native unassigned cash movement. Its gross is still 425.054222 USDT above the publisher value, and its first settled plateau exceeds 600 USDT. The price-improvement branch also misses that native plateau. Terminal trade count, flat holdings and net P&L proximity are insufficient to establish equivalence. The companion retains BTC and ETH fills and the official funding inputs as diagnostic evidence. Win rate, fees, and verified drawdown remain unscored.

## Reproduce

Run these scripts from the same scratch directory with Python, Requests and Pillow available. The stage script verifies each downloaded market ZIP against its public checksum. The builder verifies source and image hashes and independently recomputes each modeled P&L and fee from the fill rows.

1. 'python stage_5004_r89.py'
2. 'python model_5004_r89.py'
3. 'python build_5004_r89.py'
