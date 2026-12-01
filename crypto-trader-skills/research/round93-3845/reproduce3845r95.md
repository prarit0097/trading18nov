# FMZ #3845 dated NGAS signal and valuation check

The preserved FMZ chart gives one open BTC short and zero closes. The matching trade-print chart ends at 15:59 UTC on 15 January 2024. The stated P&L implies 42,204.20 USDT, which exactly matches a 15:54 trade close and 15:55 trade open as well as a 15:00 open. The official last-minute mark stays above that number. Opening-bar close and second-bar open both print 45,045.80 USDT, so the matching entry price does not resolve the native execution clock.

The dated FXCM notices establish the December 22 and January 25 expiries for the January and February 2024 NGAS CFDs. The publisher date lies in the February contract's candidate interval. FXCM's January holiday schedule places the shortened January 15 close 3.5 hours after the publisher cutoff. The unqualified publisher symbol and native archived signal remain unresolved. [November FXCM notice](https://www.fxcm.com/il/client-notifications/21-11-23/), [December FXCM notice](https://www.fxcm.com/il/client-notifications/26-12-23/), [FXCM January holiday schedule](https://docs.fxcorporate.com/il/clients-notification/2024/FXCMCFDHolidayHours-January2024-il-he.pdf).

The nearby NG sensitivity clock uses past completed values for all 10,079 decision timestamps and verifies five independently truncated prefixes in each of 24 scenarios. Each variant begins with the daily gate true and the four-hour gate false, unlike the publisher's immediate short. Each admits a later long, closes it on a later short, and leaves that short open. The same signal runs on checksummed Binance BTCUSDT and ETHUSDT archives. Diagnostic costs and signed funding appear in the report. The published run's trading score remains pending.

Run from this directory with Python 3.11+ and BeautifulSoup available.

    python fetch3845r95.py
    python -B verify3845r95.py
    Get-FileHash -Algorithm SHA256 fmz-native-round95-3845-ngas-four-hour-and-valuation.json

Fetch obtains the ETH trade, mark and funding ZIPs plus official checksums, and sends dated BTC/NGAS public history controls to FMZ. It does not use any account. Native BTC market archives and source receipts are reused under ../../round88/ngas3845. The original OHLCV and EIA settlement sources plus indicator routines are reused under ../../round94/ng4021. See that round's reproduction and local input SHA256s in this report. Obtain the hourly and daily NG files from their publisher using the documented public download. The raw NG files are not included in the handoff. [NG input exporter](https://trading-commodity.com/download/ng/), [EIA nearby futures history](https://www.eia.gov/dnav/ng/hist/rngc1d.htm), [FMZ publication](https://www.fmz.com/strategy/439065).

Verified first artifact SHA256 c1c13878bc897baaddc06dcd6c0e77e84302149fe73b9021a5c5b09eb8417111.
