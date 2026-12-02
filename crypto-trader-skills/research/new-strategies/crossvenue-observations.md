# Can an outside price identify a four-coin opportunity?

Six clock observations on 2 December 2026, 19:30–19:55 UTC, at five-minute intervals. These historical observations use the existing Delta India testnet tape. The price comparison is exploratory.

| Market | Matched clocks out of six | Best-side gross difference from the external trade, bp | Clocks clearing the allowance |
| --- | ---: | ---: | ---: |
| BTC | 5 | +0.17 to +0.45 | 0 |
| ETH | 4 | −0.06 to +1.07 | 0 |
| SOL | 4 | +116.27 to +119.56, all sell-side | 4 |
| XRP | 4 | −2.12 to 0.00 | 0 |

Only 19:45 UTC had four matched markets. Zero observed clocks had four eligible legs. All 17 matched market observations had at least three displayed contracts on the selected Delta side. The four SOL entries at 19:30, 19:35, 19:40 and 19:45 illustrate the difference between a persistent premium and a realized return. The first three Delta bid-to-ask ten-minute hypothetical shorts returned −8.03, −4.62 and −8.03 bp before costs, or −25.83, −22.42 and −25.83 bp after the 17.8 bp research budget. The fourth exit quote failed the freshness check. These were overlapping observations without submitted orders or verified fills.

## Reproduction and interpretation

1. Load the archived finalized chunks of public stream `run-1796239693917-5572` through `book_inputs.load_archive` in prospective mode. At each Unix second from 1796239800 through 1796241300 in increments of 300, use `get_book(t)` and require at most three seconds of quote/exchange age under that adapter.
2. Fetch Binance USD-M aggregate trades for each matching USDT perpetual, with `startTime=t*1000-1500`, `endTime=t*1000-1` and `limit=1000`. Discard empty or capped responses. Pick the trade with greatest exchange timestamp then aggregate ID. The matched prices were 12–749 milliseconds old. These are exchange timestamps from a later retrieval. External feed arrival timestamps and simultaneous executable external depth were unavailable. [Binance public market data](https://fapi.binance.com/fapi/v1/aggTrades?symbol=BTCUSDT&startTime=1796239798500&endTime=1796239799999&limit=1000)
3. Use the Coinbase USD spot close for the completed, positive-volume 60-second candle starting at `t-60`. The conservative allowance is 17.8 bp for the modeled Delta round trip (5.9 bp commission and 3 bp execution drag per side), plus a fixed 10 bp buffer and the absolute percentage difference of Coinbase spot from the Binance perpetual, in bp. This difference also absorbs quote-currency and inter-venue effects. Coinbase candle-end timestamps do not identify the last trade's exact age. [Coinbase historical candles](https://docs.cdp.coinbase.com/api-reference/exchange-api/rest-api/products/get-product-candles)
4. Gross buy comparison is 10,000 × (reference − ask) / ask. Gross sell comparison is 10,000 × (bid − reference) / bid. Compare the better direction with the allowance and check displayed depth on its required side. For the separate SOL ten-minute diagnostic, cover at Delta's fresh ask exactly 600 seconds later and subtract the 17.8 bp round-trip budget from the observed quote-to-quote return.

The large SOL premium persisted across the observable ten-minute exits. Realizing a cross-venue spread would also require external executable quotes, an available hedge and its costs. The present evidence supports neither a four-leg entry rule nor promotion of a SOL ten-minute trade. The observation period spans 25 minutes on one day.
