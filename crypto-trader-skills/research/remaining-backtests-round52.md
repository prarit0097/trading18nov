# Remaining BTC and ETH backtests, round 52

The resume check matched the working workbook byte-for-byte with GitHub main at commit 60032d145d899b42e45ff16155b76be55bf2d893. It matched the workbook names, review statuses, reasons and source references for all 165 pending IDs against the prior checkpoint. Both Delta Demo entry holds were present and no matching trading worker or scheduled task was running. The repository suite passed 342 tests and 89 subtests.

This round verified two additional strategies and documented one exact duplicate. Of the original 785 entries, 341 have tested historical scopes, 282 have documented exclusions and 162 remain pending. The full catalogue contains 5,693 tested strategies. Four performance rows were added.

## Verified historical scopes

| Strategy and scope | Closed lots | Gross P&L | Net after modeled fees | Net win rate | Max closed-equity drawdown |
| --- | ---: | ---: | ---: | ---: | ---: |
| #1527 BTC-heavy opening inventory | 7 | +3.42600000 USDT | −0.61589820 USDT | 14.29% | 0.73607720 USDT |
| #1527 BTC-light opening inventory | 7 | +0.68980000 USDT | −0.65704720 USDT | 14.29% | 0.77622720 USDT |
| #1527 near-balanced opening inventory | 0 | 0 USDT | 0 USDT | Undefined | 0 USDT |
| #260 dated BTC inverse quarterly future | 0 | 0 BTC | 0 BTC | Undefined | 0 BTC |

- **#1527 and #1526.** The earlier and later FMZ publications share the exact executable body and defaults. Their three isolated source traces match. The study chooses three starting wallets on the same 2019 Binance BTCUSDT depth and trade archive. The model requires signed trades through each limit and sufficient observed quantity. Independent verification checks 55 distinct trade IDs across two scenarios with fills. Both seven-close scopes lose money after a modeled 0.1% fee per side. Portfolio marks include the remaining BTC inventory. #1526 is documented as the duplicate of #1527. [Rebalance evidence](fmz-native-round59-1527-rebalance.json)
- **#260.** Original Dual Thrust logic and defaults are applied to a 48-hour study window on BTC-USD-260925, using the source-selected daily chart. Two isolated runs agree. One of the strategy's short orders fills at 77,452.10 USD, stays open at cutoff and contributes to a marked gain of 0.00000145844 BTC after the modeled taker fee. The verifier reconciles all 49 equity marks. The result row captures the one open short and zero closed lots. [Dual Thrust evidence](fmz-native-round52-260-quarter.json) · [OKX expiry specifications](https://www.okx.com/en-us/help/expiry-futures)

## Dependencies confirmed

- **#1850.** The default run produced 18,000 entry submissions, 17,999 cancellations and zero fills. A recorded-depth control of the published starting-price parameter fills 0.010 BTC at 9,617.06 USDT. The original active post-fill path then throws an undefined-variable error before any exit order. Correcting the missing state would require inferring source behavior. [Native diagnostic](fmz-native-round59-1850-postfill-diagnostic.json)
- **#4098.** The publisher screenshot visibly shows one-BTC longs and reports 218 trade events. Three independent Binance archive intervals identify the January 16, 2024, 16:00 UTC cutoff from the final candle's OHLC. Archived volume differs by 0.075 BTC. The exact order ledger and active host configuration are missing, so there is no reproducible performance row. [Publisher evidence](fmz-round52-4098-publisher-evidence.json)
- **#4910.** OKX trade and candle archives reconcile 41,881 one-minute records and 380,982 underlying prints for the selected contract, including warm-up. Two native runs match after removing runtime counters. The verifier independently checks all 10,915 regime decisions with the source's closed 30-minute and daily bars. Three sampled order windows have zero historical quantity at or through their limit before the next order. The native engine estimates quotes and fill chronology from bars, so this proves source behavior without certifying exchange fill performance. [Native diagnostic](fmz-native-round52-4910-execution-evidence.json) · [FMZ publisher](https://www.fmz.com/strategy/171038)

## Reproduction files

- The dated BTC and ETH stages and workers require the pinned FMZ engine and official OKX archives. The sandbox for the ETH case uses the published worker as replay.cjs and the pinned market-input file produced by stage_r52_4910_quarter.py. Keep the August archives in its parent aug directory and the September archives in its parent directory. The verifier expects the stage script there as stage.py, two native receipts named third.json.gz and fourth.json.gz in sandbox, the isolation result, and the captured FMZ publication as 171038.html.
- The spot verifier for #1527 uses the stage and worker under their original scratch filenames stage_marketmake.py and replay_marketmake.cjs. The #1850 diagnostic uses replay_postfill_1850.cjs. The same pinned recorded depth and signed trade tape supplies both spot analyses. Reports store the source and input digests.
- The remaining entry list is recorded in the round coverage JSON. Backtest verification compares every prior performance row, all 165 reviewed coverage addresses, table structure and native-currency numeric cells. Delta Demo entries remain on hold.
