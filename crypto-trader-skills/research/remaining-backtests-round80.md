# Remaining strategy backtests, round 80

Two strategies gained scored historical scopes, and four pending cases gained independently verified evidence. Of the original 785 cases, **418 have tested scopes, 303 have documented exclusions and 64 remain pending**. The original workbook gained three results and now includes 5,770 tested catalogue entries.

## Tested scopes

- **#245, FMZ Deribit BTC options delta hedge.** The May and June 2021 production-market replays closed after a declared manual option sale followed by the original automatic perpetual cover. Net P&L after modeled fees and historical funding was **−0.00097065743 BTC** and **−0.00144733051 BTC**, respectively. The original code retained a 10 USD short below its minimum hedge rule in April. That episode and the original author Testnet account remain unscored. The tested 0.002 BTC threshold and 07:29:30 UTC sale were explicit scenario inputs. [Evidence and reproduction](round80-delta245/deribit245-round79-reproduction.md)
- **#5981, Hummingbot Multi Grid Strike.** The ETH/USDT spot setup closed two grids under one shared balance and one pool of historical trade capacity. Across 34 matched grid round trips, gross P&L was **+0.562590 USDT**, modeled fees were **0.838235034 USDT** and net P&L was **−0.275645034 USDT**. Closed-equity drawdown was 0.28043694 USDT. Ten of the 34 lots were profitable after fees. The lots share one market session. The original Derive configuration remains unscored. [Evidence and reproduction](round80-derive5981/reproduce5981.md)

## Pending scopes

- **#643, FMZ OKEx calendar hedge.** Nine BTC, ETH and BSV maturities have 24 verified hourly bins each. The original code needs 51 and uses BSV-specific account and contract settings. The missing helper and historical account conditions prevent a scored replay. [Evidence and reproduction](round80-okex643/README.md)
- **#831, FMZ CoinEx ETH/BCH.** The public export returned the same error for the one overlapping archive month and the active BTC/USDT control. The original runtime tests verified a stale exit price and local inventory discrepancies after partial fills. [Evidence and reproduction](round80-coinex831/README.md)
- **#5983, Hummingbot PMM V1.** Eleven signed prints support a December 2025 buy and a March 2026 sale using one ETH and the original 1% spreads. The sale uses separate seeded inventory. Each date ends with an unmatched inventory change. A combined return would require the continuous intermediate strategy state. [Evidence and reproduction](round80-pmm5983/README.md)
- **#5991, Hummingbot Avellaneda market making.** An ETH/BTC replay matched 132 modeled fills to venue trade IDs, but ended with 0.2253 additional ETH. The first independently matched 0.1 ETH portion is reported separately. The account-level score stays blank. [Evidence and reproduction](round80-avellaneda5991/reproduce5991.md)

## Verification

The [coverage audit](remaining-backtest-round80-coverage.json) records all 66 cases pending at the start of the round. Independent checks verified the three scored results and four diagnostics. The repository suite passed 342 tests and 89 subtests. Both Delta Demo entry holds were present.
