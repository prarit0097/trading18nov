# FMZ #4547 complete June 1 venue-time replay

The original 51-market selector evaluated all 96 June 1, 2022 UTC decisions. The five selected Binance USD-M contracts were AXS, SUSHI, KSM, ENS and PEOPLE. The venue-time model uses received source tickers, 15-second scan offsets, the source's three-second take-profit polling cadence, a 40 ms modeled order route and four basis points per fill. Funding uses signed exchange rates and a public mark proxy. The strict common-clock checkpoint remains at the earlier KSM handoff.

The ledger contains 59 distinct modeled orders and four partial reductions. The 27 fully closed positions produced 12 net wins, 11.690260 USDT gross P&L, 10.424538544 USDT in fees and 1.267590368457 USDT net P&L after funding. The closed-cycle net drawdown was 17.7748 USDT. The separately sampled equity drawdown was 22.6909094 USDT.

Realized cash climbed from 1,000 to 1,008.577750368457 USDT, including the partial reduction and costs of the last AXS short. The remaining 11 AXS were short from 21.43. The issuer's signed 23:59 mark was 20.87, giving 6.16 USDT of unrealized P&L and 1,014.737750368457 USDT of marked equity. The source's end callback logs account status. The replay records zero terminal orders, terminal fees or forced liquidation.

At 08:00, the 21-unit AXS long paid 0.047058474099 USDT of modeled funding. At 16:00, the 23,141-unit PEOPLE short received 0.048927386556 USDT. Independent reconciliation stitched all earlier ledgers, matched source state at each decision, recalculated both funding events, independently walked cash and position changes and checked sampled marks. It reproduced the terminal wallet and equity. The result applies to the fixed June 1 scenario.

## Reproduction

Use the scratch layouts in [Round 116](../round116-4547/README.md) and [Round 117](../round117-4547/README.md), including the native ENS, PEOPLE and final AXS tapes. Place verify_4547_final_venue.py under round118/ghost-final and run it with --repo and --research-root. Use stage_stop_quotes.py with the round118/stop-native folder, the symbol and the minutes in its manifest to recreate the additional native quote windows. Skip downloads where the archived bytes match.

Run reconcile_4547_day.py with the checkout, research data root, a scratch verification output and --continuation pointing to the final replay JSON. Run create_4547_workbook_evidence.py with the final model JSON, independent audit JSON, source verifier script and desired output. The workbook row uses closed-cycle totals and reports one unsettled position. The realized workbook columns include the final partial reduction and actual modeled fees from all fills.
