# Remaining strategy backtests, round 71

One strategy gained two scored historical position rows and one manual tool received a documented exclusion. Of the original 785 cases, **399 have tested scopes, 302 have documented exclusions, and 84 remain pending**. The original workbook now contains 5,751 tested catalogue entries.

## Tested scope

**#6182, Notional Arbitrum ETH leveraged points farming.** Each funded fixed-term WETH/wstETH position fully extinguished its shares and debt. The publisher's points registry contains exactly one applicable product for each position. Actual ARB treasury credits match both entries, and the economic P&L values the tokens at the contemporaneous Chainlink ARB/ETH ratio. The original Ethereum Renzo reward allocation remains unresolved. [Detailed receipts](nonpine-round70-notional-arb-points-6182.json) · [Independent checks](round71-notional6182/README.md)

| Observed season | Credited ARB | Pool change plus ARB mark | Gas | Financing debit | Realized ETH cash P&L | ETH value including credited ARB | Closed cashflow drawdown |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 142.14974941 | +0.10125966 ETH | 0.00003221 ETH | 0.08559758 ETH | −0.01598233 ETH | **+0.01562986 ETH** | 0.32% |
| 2 | 34.01111923 | −0.02165531 ETH | 0.00068715 ETH | 0.00854431 ETH | −0.03794085 ETH | **−0.03088677 ETH** | 3.79% |

The two observed positions produced one positive economic outcome. Pool cashflows already embed any execution costs charged inside the vault. The workbook deducts separately observed gas and financing. Drawdown uses the verified cashflow checkpoints. Sale proceeds for the reward tokens were not attributed to these positions.

## Documented exclusion

**#3817, manual spot and futures hedge utility.** The publisher demonstration logs show a user manually opening and closing the simulated BTC hedge. The simulated dashboard reported an aggregate loss. The unchanged program produced no order requests across 41 flat polls at a strongly positive spread, then submitted the two legs only in the operator-button controls. Without a command, the maintenance branch can reduce an existing position imbalance. The original code contains no repeatable entry and exit decision rule. [Exact source, publisher demo and offline controls](fmz-native-round71-3817-manual-hedge.json)

## Pending scopes with new evidence

- **#1204, spot triangle.** Twelve historical route-days produced 18 actionable Buy-only polls with strict freshness. The unchanged default submitted zero orders. The published Buy-only option submitted seven passive openings across four favorable clips, with zero fills. All 1,972 official daily ETHTUSD trades matched the sampled provider's trade identities. The best five-second opportunity had zero prints. [Order-clock and trade evidence](fmz-native-round70-1204-authored-spot-triangle-lifecycle.json)
- **#5985, BTC/ETH statistical arbitrage.** The fixed 78 USDT sizing configuration yielded sufficient trade-through capacity for both entry legs in one of 102 isolated signal windows. Neither had matching maker exit capacity before the native hold transition. In the typed accounting control, two matched closing receipts left four nonzero reported holds in HEDGE mode. The ONEWAY control returned flat. [Native reconciliation and market checks](nonpine-round71-hummingbot-stat-arb-5985-hedge.json)
- **#117, #643 and #4855, external dependencies.** All six official path-level historical exports carry the same script bodies as the pinned callers. The 2021 decision modules and original template files remain unresolved. [Exact source-vintage checks](fmz-native-round71-external-dependency-vintages.json)

## Verification

The [coverage audit](remaining-backtest-round71-coverage.json) records all 86 starting cases and seven evidence changes. The Notional workbook data matched the canonical receipt hashes and both live issuer points rows. Eleven independent payout, position and on-chain oracle checks corroborated the cashflow reconciliation. The manual-tool and triangular replays each repeated byte for byte. The HEDGE diagnostic reproduced from 37 freshly staged inputs. The workbook verifier compared the historical rows, both new data rows, every coverage address and the table range. The repository suite passed 342 tests and 89 subtests. Both Delta Demo entry holds were present.
