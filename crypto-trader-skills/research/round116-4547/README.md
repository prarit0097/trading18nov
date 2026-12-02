# FMZ #4547 June 1 continuation

The modeled session uses the original holding-aware selector, 1,000 USDT starting capital, a 15-second scan delay, 40 ms of routing, no additional acknowledgement delay and four basis points per fill. Round 115 supplies the state entering 02:00 UTC. The continuation uses causal last trades for sizing and compares native order-book evidence on the collector and venue clocks. It consumes successive displayed levels when the best quote cannot fill the complete order.

At 02:00:15.080 UTC the 21-unit AXS buy used one unit at 22.98 and twenty units at 22.99. Both clocks showed the same walk despite different last depth update IDs. The verified AXS depth and SUSHI depth include the recovery snapshots after a collector disconnect around 02:46 UTC. The evidence rejects fills during a gap and uses a fresh snapshot with linked incremental updates for later decisions. [Binance order book rules](https://developers.binance.com/en/docs/products/derivatives-trading-usds-futures/websocket-market-streams/How-to-manage-a-local-order-book-correctly) · [Tardis native stream format](https://docs.tardis.dev/historical-data-details/binance-futures)

## Reproduction

Reuse the earlier source, candle and scratch layout from [Round 115](../round115-4547/README.md). Store the Round 115 correction code and report under round115/ghost-session in the research root. Run collect_axs.py and then collect_axs.py continuation from round116/axs4547 under that root. Run stage_sushi_continuation.py with round116/ghost-native/SUSHIUSDT as its output folder. Preserve the committed receipt hashes. If verified raw files are already present, reuse them. Funding and mark studies read public data. Keep archive downloads in scratch.

Run stage_4547_issuer_session.py with the research data root to stage or verify the 15 checksum-pinned mark, aggregate-trade and funding files for the selected symbols. Run verify_4547_next_segment.py with --repo, --research-root and the modeled --through minute. Then run verify_4547_economics.py with the Round 115 correction JSON, the continuation JSON, the round116/ghost-issuer folder and a new scratch output path. It recomputes order economics with Decimal arithmetic, verifies the arrival price caps against signed minute mark ranges and calculates drawdown from completed marks plus fill events.

The separate funding packet checks verified rates against Binance's public response and distinguishes the nominal venue-time mark from the last mark received before settlement. Apply the packet only where the full replay demonstrates a held position at the relevant clock. The late-session metadata lists compressed archive options and their clock and sequence limits.

## Verified window

The replay validated 13 closed position cycles through the 04:45 UTC swap. Seven finished positive after fees. Gross P&L was +3.192 USDT, fees were 4.99406 USDT, funding was zero and net was −1.80206 USDT. The sampled equity drawdown was 22.6909094 USDT. Completed one-minute marks and execution-time equity are the sampling basis. The two causal Last interpretations at 04:30 produced identical orders and cash. The modeled portfolio is flat just before the next AXS short. The workbook keeps this as evidence for a pending full-session backtest.

The later AXS tape is staged for the next replay. Use collect_native_axs.py and verify_native_axs.py in round116/axs-late-depth under the research root. The 53 compressed slices from 04:46 through 13:30 contain 805,697 native updates with linked predecessor IDs and no provider disconnects in that interval. The late quote manifest covers five exact decision minutes. This verifies data availability through 13:30. The modeled order ledger currently ends at 04:45.
