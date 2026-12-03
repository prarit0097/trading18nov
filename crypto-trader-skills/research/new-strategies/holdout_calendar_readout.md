# Two fixed 2025 calendars for historical research

**Delta India production has complete one-minute trade and mark candles for all four coins on all 30 dates. Delta India testnet returned zero candles for the same requests.** The two periods were fixed before checking availability or prior use. This work evaluated timestamps, volume and price-field integrity. Price changes, directions, strategy returns and P&L were left unscored.

### Four-coin coverage

Each 15-day period contains 1,080 clocks at UTC minutes 05, 20 and 35. The endpoint test requires at least three contracts traded in the entry minute and again ten minutes later on BTC, ETH, SOL and XRP. The path test additionally requires an active trade candle and a mark on all 11 minutes and all four coins. The final column also requires 65 consecutive preceding minutes of the same evidence inside the registered period.

| Fixed UTC dates | Venue | Scheduled | Both endpoints | Full 11-minute path | Path plus warm-up |
|---|---|---:|---:|---:|---:|
| Sep 1–15, 2025 | Production | 1,080 | 1,069 | 1,045 | 973 |
| Sep 1–15, 2025 | Testnet | 1,080 | 0 | 0 | 0 |
| Nov 1–15, 2025 | Production | 1,080 | 1,072 | 1,051 | 980 |
| Nov 1–15, 2025 | Testnet | 1,080 | 0 | 0 | 0 |

All 480 day/coin/series calls succeeded. The 240 production replies each contained 1,440 aligned and valid minute bars. The 240 testnet replies each contained an empty result. No duplicate, off-grid or malformed rows were detected. There were zero paired testnet/production clocks in both blocks. Per-day production coverage for the strictest condition ranged from 58–72 of 72 clocks in September and 55–72 in November. The daily table and timestamp masks preserve the individual dates. [Daily counts](holdout_calendar_results.json) · [Timestamp and volume masks, original URLs and raw hashes](holdout_calendar_coverage.json.gz)

| Production minutes with at least three traded contracts | BTC | ETH | SOL | XRP |
|---|---:|---:|---:|---:|
| September, of 21,600 per coin | 21,596 | 21,600 | 21,577 | 21,524 |
| November, of 21,600 per coin | 21,563 | 21,564 | 21,536 | 21,538 |

### What these dates can establish

The portfolio rules learned from the 2026 ledger were developed **after** both 2025 blocks. A rule fixed before opening these sealed returns can test transport to an older production market. These periods cannot establish chronological out-of-sample performance for that rule, future demo execution, or available liquidity at a candle's opening price. Historical spreads, account admission, order fills and fees remain separate questions. September's data are 444–458 days old and November's 383–397 days old as of December 3, 2026.

The new-strategies inventory recorded **68 pre-existing market packs and registration/manifest files** and checked calendar dates, timestamp-bearing fields/arrays, public request spans and available raw candle times. The earlier residual-replication study had already registered **all 15 November dates** for testnet. Its sealed five-minute November capture was empty, including the separate November 15 endpoint check. The inventory found no matching September date or production candle timestamp from these blocks in the enumerated files. These checks do not certify unseen dates across other repositories, strategy catalogs, charts, user work or historical third-party data. The two frozen periods have been retained regardless of coverage or overlap. [Inventory and source digests](holdout_calendar_inventory.json) · [Earlier registration](residual_replication_enrollment.json)

### Verification

The original public response bytes are sealed in 480 compressed files on the research drive. The portable evidence contains no price levels. An independent replay regenerated all day/coin masks from the raw replies and recalculated every per-day and portfolio count using explicit sets of minutes. To verify the portable results run `python -B holdout_calendar_check.py`; on the capture host add `--raw` to verify original replies. The two registered blocks and the zero-testnet finding can now be referenced before registering any new price-outcome test. [Frozen protocol](holdout_calendar_protocol.md) · [Independent checker](holdout_calendar_check.py)
