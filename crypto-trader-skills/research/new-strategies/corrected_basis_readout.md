# Does a movement in executable prices validate the mark signal?

The December 3, 15:25 development signal lost a modeled $4.31 after base costs. BTC contributed more than the entire basket's projected edge. The revised rule estimates a separate native midpoint/mark ratio for each coin from earlier observations, then asks whether quotes have already moved toward the corrected target faster than marks have moved. It checks the spread, the adverse tick-rounded IOC cap, the protective bracket around that cap, the signed portfolio reserve, and strictly positive room after 1.5× costs *before* a proposed entry. All four coins and three contracts per coin remain mandatory. [15:25 development evidence](mark_frontier_forward_readout.md) · [Registered prospective rule](corrected_basis_protocol.md)

## Precommitted public-market observations

At **17:20:25 UTC**, 9/12 BTC, 0/12 ETH, 10/12 SOL and 12/12 XRP baseline observations had both a usable quote and mark. All four markets had valid marks at all twelve baseline clocks. BTC and ETH quotes exceeded the three-second freshness limit at the decision. XRP's corrected direction disagreed with an earlier valid observation, while SOL and XRP's potential stressed contributions were both negative. There was no eligible offer. The delayed-entry diagnostic also found a BTC bracket violation and an ambiguous XRP direction, and the ten-minute endpoint had fresh books for BTC, SOL and XRP only. The archived market stream supplied 64,776 native packets up to the fixed cutoff. Independent full-prefix replay matched all 26 registered diagnostic timestamps and confirmed the decision had been written strictly before hypothetical entry. [17:20 verified result](corrected_basis_1796318400_results.json.gz) · [Native evidence and original decision](corrected_basis_1796318400_public.json.gz)

The owner paused the second window before its scheduled **17:40:25 UTC** decision. Registration and three earlier clock probes were preserved, and the witness process was verified stopped at 17:40:17 UTC. No decision or endpoint observation exists for this window. Across the two scheduled windows, one completed and rejected its signal, and one was interrupted before its decision. The admitted sample is empty. [17:40 pause checkpoint](corrected_basis_1796319600_pause.json)

## Three earlier ten-day periods using public native minute prints

The trade-price sensitivity admitted **zero of 720 hourly opportunities**. Three August snapshots had consistent directions and trade-led narrowing. Even with zero assumed spread, their stressed projected returns at the adverse entry cap were −$1.4394, −$1.3988 and −$1.2115. Each also breached SOL's protective bracket. The result gives no sample of winning or losing trades. The simulated account stayed flat throughout each block. [Frozen candle sensitivity](corrected_basis_history_protocol.md) · [Clock-by-clock results](corrected_basis_history_results.json.gz)

| Testnet dates, 2026 | Scheduled hourly opportunities | Active input history missing | Inconsistent or flat directions | Failed trade-led narrowing | Failed decision cost or cap | Admitted |
|---|---:|---:|---:|---:|---:|---:|
| July 11–20 | 240 | 218 | 21 | 1 | 0 | 0 |
| August 11–20 | 240 | 222 | 12 | 3 | 3 | 0 |
| November 22–December 1 | 240 | 216 | 22 | 2 | 0 | 0 |

These dates precede the December development signal. Historical candles provide trade and mark prices, but omit the contemporaneous spread, executable depth and actual fills. Positive candle activity would still be insufficient to validate execution. The independent audit verified 240 original Delta API responses and rebuilt all 720 classifications using exact rational arithmetic. Synthetic tests separately exercised a positive signal and negative net endpoint, a persistent basis, mark-only narrowing and a breach of the spread cap. Run `python -B corrected_basis_history_checks.py --raw` and `python -B corrected_basis_checks.py --fixtures` from this directory. [Candle audit](corrected_basis_history_checks.py) · [Native book and witness verification](corrected_basis_checks.py)
