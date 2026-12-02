# July to November 2022 portfolio replay

The five sessions were selected before downloading data. Each began with the same hypothetical wallet and ran on the original strategy bytes. Four sessions completed. September stopped at a sell where the top of the recorded book could not support the whole order. Across the batch, 39 of 40 intents became modeled fills.

The July 1 session produced two complete ETH FIFO lot offsets. The table uses modeled executable bid and ask prices, with fees converted to USDT at each fill.

| ETH lot opened UTC | Fully offset UTC | Gross USDT | Fees USDT | Net USDT |
|---|---|---:|---:|---:|
| 00:01:00.100 | 17:39:00.100 | 1.459168624 | 0.301105026746 | 1.158063597254 |
| 03:52:22.100 | 20:18:58.100 | 0.275706788 | 0.052876173398 | 0.222830614602 |
| Total | | 1.734875412 | 0.353981200144 | 1.380894211856 |

Both completed lots won. The closed-lot equity curve had zero realized drawdown. The full cash, BTC and ETH wallet had 6.5622% marked drawdown, or 682.080225 USDT. Two BTC lots and five ETH lots remained unsettled. The separate Realized columns include all matched slices and all fill fees, for 4.012895 USDT gross and 3.224924 USDT after fees.

Both July 1 exchange-info captures contained complete BTCUSDT and ETHUSDT records in the response prefix. Their limit, price, quantity and notional rules agree. Four publisher checksums pin the two symbols' aggregate trades across the midnight boundary. All 18 prices passed both archived rule snapshots and the price filter for every weighted average in the witnessed five-minute price interval. The archived metadata was captured at 23:40:45 and 23:41:11 UTC. Intraday continuity, 100 ms arrival and 0.1% regular-user taker fees remain replay assumptions. The two modeled wins are a sample of two. [July 1 metadata](https://web.archive.org/web/20220701234111id_/https://api.binance.com/api/v3/exchangeInfo) · [Binance public trade archives](https://github.com/binance/binance-public-data) · [BTC fee schedule](https://www.binance.com/en/support/announcement/detail/10435147c55d4a40b64fcbf43cb46329)

## Reproduce

Use a scratch directory. Copy protocol.md into it, then run stage-quotes.py against that directory. The registered session paths and recorded hashes are in archive-receipts.json. Use the pinned original strategy and rule witness inputs described in [the Round 93 replay](../round93-4925/README.md). Keep replay-halfyear.py next to protocol.md when running it. For each date, the replay takes the date, the Round 103 replay adapter, then its normal arguments. The quote directory and output JSON belong in that date's scratch subdirectory.

Run verify-halfyear.py with the Round 106 verify-spring.py path, the scratch root, the quote receipt and the desired halfyear-audit.json path. Use stage-july-trades.py, capture-july-prefix.py and capture-historical-filters.py to recover the separate market-rule evidence. The last script reads filter-discovery.json from scratch. Run verify-july-venue.py and seal-halfyear-score.py on the verified scratch bundle to regenerate the scored result.
