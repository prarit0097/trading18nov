# FMZ #1204 matched hedge sensitivity

The unchanged Buy-only source completed one flat historical replay with a two-ETH maker cap and a matching two-ETH maximum hedge, using modeled 40 ms exchange-call latency. It sold two ETH into exactly 0.10685 BTC, then sold that full BTC amount at the published Binance lot precision. Both ETH and BTC balances returned to zero with zero open orders. Independent public wire checks and official trade receipts corroborate the market capacity.

The closed route generated 9.517653 DAI before fees and 4.58118553875 DAI after fees at the source rate. The separately funded BNB model used 0.0221963465 BNB of the assumed 0.1 BNB reserve. The actual historical fee conversion averages are unavailable, so the report values fees using independently verified causal market prices. The closed drawdown is zero. The sampled intratrade drawdown was 3.9493518415 DAI, or about 0.03579% of peak marked quote equity.

The grid was fixed before these runs on a previously examined July market clip. The 20 ms primary and the other active runs retained inventory. This result measures one execution lifecycle, with no support for a population win rate. The original published Test setting sent zero orders and the Round96 evidence stays available.

## Reproduce

Use the Round96 archive and pinned source dependencies documented in the preceding report. Copy its 1204.md, job.json and runtime-input1204.json.gz to an isolated scratch path. Run stage_1204_matched.py using the prior scratch path, then run the matched replay twice with the established no-network runner. Save the outputs as matched1204.json.gz and matched-repeat1204.json.gz.

Run fetch_1204_bnb.py and fetch_1204_wire.py for the historical fee and public depth checks. Run verify_1204_matched.py and verify_1204_wire.py with the prior archive path. Finally run build_1204_matched_report.py. The report embeds the published evidence and verifies the deterministic runtime output hash.

