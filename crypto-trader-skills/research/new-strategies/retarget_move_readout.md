# Bitcoin mining retargets and ten-minute trading costs

None of the 49 held-out adjustments with a verified node receipt forecast a large enough move to justify the modeled trade. The largest absolute forecast was **4.01 basis points**, against a 26.7-basis-point hurdle. All five settled four-coin baskets in the separate quarter-first diagnostic lost money after costs. The ten-minute rule has no evidence supporting demo deployment.

## Event and integrity

Each Bitcoin mainnet period contains 2,016 blocks. The event here is the BlockCypher node's recorded receipt of the first block at the new target. The retarget is already computable once the previous period's last block is known. The experiment tests persistence after confirmation. The miner's header time alone can precede or follow a node's receipt. The modeled entry was at least one minute after the node timestamp, at the first eligible five-minute boundary plus one minute. Actual data delivery to an individual trader was unobserved. [Bitcoin protocol](https://developer.bitcoin.org/devguide/block_chain.html) · [BlockCypher block and received_time fields](https://www.blockcypher.com/dev/bitcoin/#block)

There were 104 adjustments in the study calendar. Of 54 training adjustments dated 2023–2024, 53 lay outside funding windows. The equal-weight BTC/ETH spot slope was −0.002724301953 per unit fractional difficulty increase. Training ended before any of the 50 later adjustments. The target magnitude came from the exact compact targets in successive periods. The block hash was reproduced from the 80-byte header, proof of work was checked against its target, and the Mempool project confirmed the canonical height, hash and difficulty. [Mempool public API](https://mempool.space/docs/api/rest)

One October 3, 2026 adjustment lacked a verifiable BlockCypher receipt after the public endpoint returned HTTP 429. Its target and block hash were independently available, so the next adjustment could still be priced. October 3 was the first retarget in its quarter and was kept missing in that diagnostic. The February 19, 2026 retarget was the largest measurable held-out forecast. Difficulty rose 14.7252%, the model projected a 4.0116-basis-point decline and the reference subsequently rose 9.3002 basis points. The missing release clock prevents a fully observed performance statement for all 50 dates. [Missing receipt block](https://mempool.space/block/000000000000000000001e39df127cbab82a824ac43cfcdbf62e59f6a08b9f0b)

## Results

| Spot BTC/ETH ten-minute reference | 2025 | Jan–Nov 2026 |
|---|---:|---:|
| Registered adjustments / evaluable forecasts | 26 / 26 | 24 / 23 |
| Forecasts above stressed cost | 0 | 0 |
| Correct gross direction | 12 / 26 | 12 / 23 |
| Direction profitable after base / stressed costs | 2 / 1 | 3 / 2 |
| Actual absolute move above stressed costs | 3 / 26 | 4 / 23 |
| Mean signed gross move, basis points | −2.78 | +0.68 |
| Mean signed net move at base costs, basis points | −20.58 | −17.13 |

The protected native diagnostic takes the first retarget of every quarter regardless of predicted magnitude. India production and testnet each had seven timing-verified diagnostic offers. On production two of four 2025 offers settled, one breached the modeled combined budget and one had an unknown exit. In 2026 all three offers settled. On testnet none of the seven offers had four eligible coins under the frozen public-data checks. No exchange orders were placed.

| Four-coin production replay, USD, per-offer independent cash | 2025 | Jan–Nov 2026 |
|---|---:|---:|
| Settled baskets / wins | 2 / 0 | 3 / 0 |
| Gross / fees / execution drag | +0.028500 / 1.024825 / 0.521098 | +0.114900 / 1.659634 / 0.843882 |
| Net at base / stressed costs | −1.517423 / −2.290384 | −2.388616 / −3.640374 |
| Matched always-long / reversed net | −1.574423 / −1.574423 | −0.816016 / −2.618416 |
| Sequential account terminal P&L / drawdown | Unknown / unknown | −2.388616 / 2.388616 |

Known diagnostic net P&L was −$3.906039 across the five settled baskets. Reinvested 2025 P&L is unknown following its unresolved exit. The original strategy entered zero modeled baskets on the 49 measurable held-out signals. Those vetoes do not provide a trading win rate.

Replay with `python -B retarget_move_delta.py`, then independently verify with `python -B retarget_move_checks.py`. To revalidate the original raw source receipts in the F cache, add `--raw` to the verifier. It checked the 104 calendar events, 204 spot responses, 210 native Delta pages, six strategy/control arms, modeled costs and sequential capital. Original files are hashed alongside the portable extracts. Results SHA-256 is `392bc79e127103f1cd7bdf253a5a6f4c32d53c9a724eb0c0f138f0d809c5a891`. [Frozen protocol](retarget_move_protocol.md) · [Source evidence](retarget_move_blocks.json.gz) · [Independent verification](retarget_move_checks.py)
