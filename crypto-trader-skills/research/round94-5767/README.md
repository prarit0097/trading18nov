# FMZ #5767 KuMEX BTC calendar spread

The publisher describes a 1-minute, one-for-one BTC perpetual versus quarterly spread. The executable polls last prices and position states sequentially, places separate limit orders and sleeps 60 seconds. Its external configuration selects both contracts, mean, threshold, leverage, size and sandbox. The publisher's 35 USD mean and 50 USD short-entry example define an illustrative threshold family below 15 USD when interpreted with the source's strict comparison. The original deployed configuration remains unverified. [FMZ #207009](https://www.fmz.com/strategy/207009).

Venue metadata and archived aggregate prices identify two distinct inverse quarterly candidates on the publication date, XBTMM20 and XBTMU20. Each classic 1-minute query over May 12–15, 2020 is empty, while each 8-hour query returns ten bars. The venue's public archives have no signed 2020 contract tapes for those quarterlies. The June release announcement schedules 04:00 UTC on June 26, while the current contract record has 12:00 UTC and a nonempty 08:00 UTC candle of 48,788 lots. The September announcement and metadata both use 08:00 UTC. The exact June settlement price remains unresolved. [June announcement](https://www.kucoin.com/announcement/en-the-bitcoin-delivery-contract-xbtmm20-has-been-released-on-kumex), [September adjustment](https://www.kucoin.com/announcement/en-adjustment-of-kumex-bitcoin-quarterly-contract-settlement-time-effective-september-2020).

The January 1, 2023 inverse pair supplies two signed pages of evidence. The first plausible long signal at 00:06 UTC is at 11 USD, and an exit-condition witness at 02:01 UTC is at 94 USD. Opposite signed prints strictly through the proposed opening prices occur 159 and 111 seconds after the two limit intents. The first analogous closing prints occur about 35 and 124 minutes after the close-condition sample. This does not establish actual immediate fills or the lifecycle of overlapping GTC limits. March 31, 2023 quarterly signed prints reconcile exactly to the official daily OHLC and volume. Their activity shows that the archived API's pre-launch settlement timestamp is unsuitable as an expiry clock. [KuCoin public signed market archive](https://historical-data.kucoin.com/index.html?prefix=data/futures/daily/trades/).

The separate 2025 offline replay runs the unmodified original Python on XBTUSDM and XBTMH25 with a normalized single inverse lot per leg and 1x leverage. At 21:58 UTC the reconstructed spread is minus 433.50 USD. The 100 ms displayed book witness fills a modeled buy at 86,044.40 and modeled sell at 86,524.60. The 0 and 250 ms sensitivity cases use the same displayed prices, including a 25 ms sequential offset for the second order. Combined opening fee under a 0.06% taker model is 0.00000001390758817487414 XBT. The subsequent minute spread never rises above minus 352.10 USD, so the source issues no close for either lot before the last available sample. This window provides an entry-only capacity test. [Tardis exact KuCoin book coverage](https://docs.tardis.dev/historical-data-details/kucoin-futures).

The prior exact source control found two negative quantities on short-spread close. The new long-spread opening runs the original calls and leaves both lots open at the end of the tape. The workbook remains Pending and no performance rows, realized P&L, or drawdown are asserted.

## Reproduce

Use the source Markdown from FMZ catalogue commit 7853bb2bf262c4567ac238d3552d97f0e50cb801 as 5767.md. The JSON records the source hash and the market archive hashes and download URLs. The raw archives remain local.

~~~powershell
python probe_kumex5767.py
python terminal_samples5767.py
python download_alternate5767.py
python verify_kumex5767_r94.py
python audit_kumex5767_r94.py
~~~

The two verification scripts use independent quote scans against the public tapes. They confirm order price limits, available size, modeled entry fees, absence of observed exit signals and Pending workbook status.
