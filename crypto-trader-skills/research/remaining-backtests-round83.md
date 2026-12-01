# Remaining strategy backtests, round 83

Two strategies gained scored historical scopes and four pending cases gained verified evidence. Of the original 785 cases, **424 have tested scopes, 304 have documented exclusions, and 57 remain pending**. The workbook gained two result rows and now includes 5,776 tested catalogue entries.

## Tested scopes

- **#4425, FMZ BTC dual-wallet hedge.** Four modeled fills formed one paired 0.022 BTC cycle per wallet. A native Binance sell-initiated print crossed the original short target, and the FMZ orphan routine canceled the other protections and closed the remaining long. Both wallets ended flat. Gross P&L was **−0.17798 USDT**, fees were **0.32941502 USDT**, opposite funding cashflows canceled, and net P&L was **−0.50739502 USDT**. Marked drawdown was 0.54411693248 USDT. Wallet state, order receipt and matching are explicit simulation inputs. [Evidence and reproduction](round83-paired4425/reproduce4425.md)
- **#5991, Hummingbot Avellaneda market making.** The fixed Binance ETH/BTC scan covered 22 one-hour session starts. Thirteen sessions restored their starting inventory with all orders finished. Nine ended with outstanding inventory exposure. The 13 closed cycles produced **−0.00002740000 BTC gross**, **0.00034652145 BTC modeled fees**, and **−0.00037392145 BTC net**. Six won before fees and zero after fees. Cumulative closed-cycle drawdown was 0.00037392145 BTC. The independently checked trade archive, session-level marks and open inventory are included in the evidence. The original November 18 venue book remains unavailable. [Evidence and reproduction](round83-avellaneda5991/README.md)

## Pending scopes

- **#358, FMZ FMEX trading mining.** The dated test shows 10-contract order intent on each side and zero order IDs. Offline controls reproduce the earlier order handling issues and the later undefined helper. Historical fills and same-account reward settlement remain unverified. [Evidence and reproduction](round83-fmex358/README.md)
- **#4699, FMZ variance reversion.** Ten chart markers independently matched BTC candle times. The publisher estimated 1,348.75 USDT return, and the evidence identifies a 4.149449416999 USDT unitemized difference against displayed closeout and fees. The historical Cboe input clock and exact fills remain unresolved. [Evidence and reproduction](round83-variance4699/README.md)
- **#5004, FMZ moving average envelope.** A primary publisher screenshot identifies 50,000 USDT starting capital, a 4,974.06 USDT estimated return and a UTC+8 display clock. The remaining settings, individual fills and 24.20 USDT unitemized result difference prevent independent scoring. [Evidence and reproduction](round83-envelope5004/README.md)
- **#5994, Hummingbot hedge.** The three historical sessions tested 4,317 source decisions, five modeled sells and six dated funding events. All finish with added open short exposure. The fee-inclusive marks remain separate from closed-trade scores. [Evidence and reproduction](round83-hedge5994/README.md)

## Verification

The [coverage audit](remaining-backtest-round83-coverage.json) accounts for all 59 cases pending at the start of the round. The 22 Avellaneda replay receipts reproduced byte-for-byte. The project suite passed 342 tests and 89 subtests. Both Delta Demo entry holds were present.
