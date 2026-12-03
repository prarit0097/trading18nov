# Ethereum lending liquidations and four Delta perpetuals

The fixed rule produced one proposal across 2,160 scheduled decisions. Both Delta candle venues rejected the proposed basket because the preceding one-minute trade data did not show activity on every coin. There were zero settled baskets and the win rate is undefined. No account order was placed. The threshold, WETH collateral, eligible debt currencies and ten-minute basket were fixed before inspection. [Registered protocol](lending_liquidation_protocol.md)

| UTC period | Scheduled decisions | All Aave pool liquidation logs | WETH collateral with USDC/USDT debt | Decisions at or above 100,000 confirmed units | Settled on Delta demo / production |
|---|---:|---:|---:|---:|---:|
| July 11–20 | 720 | 23 | 6 | 1 | 0 / 0 |
| August 11–20 | 720 | 58 | 4 | 0 | 0 / 0 |
| November 22–December 1 | 720 | 49 | 13 | 0 | 0 / 0 |

At 22:20 UTC on July 19 the 15-minute observation interval contained 215,338.250179 nominal stablecoin units of confirmed debt. Counting only mark-price endpoints would have given the short basket −$0.11722 on demo and −$0.08447 on production after estimated costs. The account model held cash in each period. It incurred zero trading fees, realized P&L and drawdown. Neither mark comparison supplies a verified entry or exit. The event records liquidation, and any subsequent sale of collateral is unknown. [Original chain data](lending_liquidation_chain.json.gz) · [Modeled decisions and venue outcomes](lending_liquidation_results.json.gz)

MEV Blocker and Routescan independently enumerated all 130 logs in the three block ranges. The 23 eligible logs matched independent transaction receipts and the timestamps of their original and twelfth following canonical blocks. Earlier broad requests at PublicNode and dRPC returned errors. The optional Blockscout capture stopped at HTTP 429. Those routes contribute no evidence of zero events. The independent portfolio replay checked all 2,160 classifications, 24 account/policy paths and 12 paired comparisons. Run `python -B lending_liquidation_checks.py` for the offline portfolio checks and `--raw --network` to additionally check original data and registry evidence when services are available. [RPC range proofs](lending_liquidation_rpc_ranges.json) · [Independent indexer proofs](lending_liquidation_index_ranges.json) · [Receipt proofs](lending_liquidation_receipt_proof.json) · [Verifier](lending_liquidation_checks.py)

The September–October follow-up would test the first eligible minute after an event instead of sampling fixed clocks. Its rule and partial acquisition script were written before the owner paused. No data was collected and no result exists for that follow-up. [Follow-up protocol](event_lending_protocol.md)
