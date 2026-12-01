# Remaining strategy backtests, round 73

One BTC strategy gained a scored historical scope. Two cases gained new source and market-data evidence. Of the original 785 cases, **402 have tested scopes, 302 have documented exclusions, and 81 remain pending**. The original workbook gained one result row and now has 5,754 tested catalogue entries.

## Tested scope

**#4406, FMZ Binance–OKX perpetual net hedge.** The unchanged source completes one modeled 1 BTC cycle on each venue after applying a BTC-specific contract multiplier and price precision. The published entry and exit thresholds are retained. One of 17 July opening-first pairs passed all four size and price checks. The cycle lost 15.40 USDT before fees and 142.0041 USDT after 126.6041 USDT in modeled fees, with zero funding. Both positions ended flat. Closed and marked drawdown were 142.0041 USDT, or 0.071% on the modeled 200,000 USDT portfolio. Close-based win rate was 0 of 1. This is a single depth-qualified sample with explicit fee, latency and net-mode assumptions. The original deployment remains unverified. [Market and fill evidence](fmz-native-round73-4406-perpetual-net-hedge.json) · [Reproduction](round73-hedge4406/README.md)

## Pending scopes with new evidence

- **#4425, FMZ BTC dual-wallet hedge.** The publisher and pinned script match. From 1,550,496 USD-M quotes and 135,777 mark observations, the replay verifies the opening 0.022 BTC long and short requests, original stop construction and a conditional flatten request for both wallets at 16:16:05 UTC on October 1, 2020. Five historical best quotes matched full depth snapshots. The original target queue, stop activation and native closed fills remain unverified. [Decision record](fmz-native-round73-4425-btc-dual-wallet.json) · [Reproduction](round73-paired4425/README.md)
- **#5981, Hummingbot Multi Grid Strike.** The public Derive ETH configuration contains one grid and requests 2,697 USDC against 300 USDC declared capital. Its HEDGE mode is incompatible with the pinned connector and the requested 5× is unapplied. Three days yielded 1,590 eligible settled prints, including 97 in the intended price band. Dated executable quotes and funding for those sessions remain missing. [Configuration and tape evidence](nonpine-round73-hummingbot-multi-grid-5981.json) · [Reproduction](round73-multigrid5981/README.md)

## Verification

The [coverage audit](remaining-backtest-round73-coverage.json) records all 82 starting cases and the three updated dispositions. Both FMZ offline runs reproduced byte for byte. Independent calculations checked the four #4406 modeled fills and the #4425 quantity, funding fixture and stop arithmetic. The #5981 verifier reproduced its report from 20 pinned files and seven staged public inputs. Workbook verification preserved historical rows and formatting, validated all updated coverage cells and matched the results table. The repository suite passed 342 tests and 89 subtests. Both Delta Demo entry holds were present.
