# Depth replenishment at 03:45 UTC on December 3

**Zero of four coins formed the registered queue pattern.** The public tape crossed the entire decision and entry window at 03:45:02.020 UTC. All four coins had three valid relative-clock feature snapshots with increasing book updates and an eligible, size-supported quote within the two-second entry window. The rule required two patterns, including BTC or SOL. It proposed no four-coin basket. The 03:55 endpoint falls outside this checkpoint. No trade, fee or net return is attributed to this observation. [Frozen rule](depth_replenishment_protocol.md) · [Public receipts](depth_replenishment_0345_evidence.json.gz)

| Coin | Smallest displayed top size across both sides of the four selected quotes, contracts | Why the pattern failed |
|---|---:|---|
| BTC | 1,568 | The deeper imbalance had the wrong sign and the midpoint drift exceeded one initial spread. |
| ETH | 1,305 | The near-imbalance shift was below 0.20, both imbalance signs failed and the midpoint drift exceeded one initial spread. |
| SOL | 1,087 | The near-imbalance shift was below 0.20 and nonmonotonic, the final near sign failed, and the midpoint drift exceeded one initial spread. |
| XRP | 79,516 | The deeper imbalance had the wrong sign. |

The strict wall-clock sensitivity admitted zero of four entry books. For all 16 selected receipts the exchange publication timestamp was **112.748–117.678 ms later** than the local receipt clock. Displayed size exceeded the required three contracts on both sides throughout the selected snapshots. An actual order execution would require additional evidence.

The portable extract includes the original capture-start record and all 192 consecutive public tape records numbered 17,032 through 17,223. It spans both edges of the four sampling windows. Its original compressed stream prefix contained 726,426 bytes with SHA-256 `0705b2cc01cc7fe764a58d220a603862429b553a255b9282ea89f79a708c6955`. Running `python -B depth_replenishment_0345_check.py` checks wall and monotonic receipt order, reconstructs the selections, recalculates the features, and verifies strict-clock failure. The independent calculation and the registered scorer agreed on both outcomes. [Independent verifier](depth_replenishment_0345_check.py) · [Registered scorer](depth_replenishment.py)
