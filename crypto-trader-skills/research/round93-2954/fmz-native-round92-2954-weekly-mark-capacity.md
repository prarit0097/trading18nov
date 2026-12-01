# FMZ #2954 native weekly clock, valuation mark and opening capacity

The saved BTCUSDT perpetual backtest has eleven execution records, both directions, and a terminal 2.336 BTC long. The exact earlier execution ledger and effective Pine settings remain unresolved. [FMZ publisher](https://www.fmz.com/strategy/430572) · [Native screenshot](https://www.fmz.com/upload/asset/195b667574c43be95b7.png)

## What the archive confirms

- At the historical template's 10× leverage, 4,400.5803936 USDT margin for 2.336 BTC implies 18,838.101 USDT entry. The January 13, 2023 00:00 UTC Binance opening minute matches after a 0.001 simulator price increment. Adding the native unrealized P&L per BTC gives exactly 29,948.00.
- That implied valuation exactly matches the April 12 15:59 UTC Binance minute close, the April 12 16:00 minute open and the April 12 16:00 hourly open. This is a UTC+8 midnight boundary earlier than the separately displayed April 13 account update.
- Both native red short bands occupy the same eleven solid rows. The final blue long spans 26 rows, consistent with the native labels of one BTC short and 2.336 BTC long. Five orange volume cohorts aggregate the eleven execution records.
- The first January 13 signed aggregate appears at 00:00:03.551 UTC and buys 0.041 BTC at 18,838.10. Within the first five seconds, separate buyer-aggressor aggregates total 13.162 BTC at that price. There is no official daily best-bid/ask archive for this date at the checked URL. The first available percent-bin depth record arrives at 00:01:31 and does not expose best-quote capacity. These data cannot establish whether a combined closing and opening order totaling 3.336 BTC could execute at the simulator price at midnight.

[Historical FMZ settings screenshot](https://www.fmz.com/upload/asset/28e144a607cf6db6c50f6.png) · [Binance archives](https://github.com/binance/binance-public-data)

## Weekly gate and source limits

A 42-phase fit across 879 exact orange ZigZag raster samples reveals Thursday-aligned weekly chart vertices. The best weekly spline averages 0.198 pixel error and has less than one pixel maximum error. Its geometry provides the chart phase while leaving the exact weekly pivot values unresolved.

A separate search compared 11,444 source-context variants with that fixed Thursday chart gate. Even the best numeric branch put only 206 of 879 samples within three pixels. The best developing branch put 195 samples within three pixels. A chart date phase alone cannot determine the requested weekly values.

The FMZ source declares Pine v2 and uses the later request.security namespace. Historical legacy Pine defaults can reveal an unfinished week's ultimate high or low early. The source also defaults the short branch to literal zero while the native image shows positive short sizing. The contemporaneous FMZ template illustrates a one-unit default and a one-unit minimum, but does not establish that the original compiler treated explicit zero the same as an omitted quantity. The native closing ledger, exact short planner and full capacity remain unverified. A scored BTC or ETH result is not available from this checkpoint. [Legacy Pine context and lookahead](https://www.tradingview.com/pine-script-docs/v3/essential/context-switching-the-security-function/) · [FMZ Pine documentation](https://www.fmz.com/doc/9293)

## Reproduce

Install Python dependencies Requests, NumPy and Pillow. Run the staging, clock probe and verification scripts from the same directory. Staging verifies each venue ZIP against its official checksum.

1. `python stage_2954_r92.py`
2. `python probe_clock_2954_r92.py`
3. `python verify_2954_r92.py`
