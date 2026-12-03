# When the mark gap closes, which price actually moves?

Across four complete morning recordings, seven of the sixteen coin observations had a definite initial direction plus both ends of the fixed ten-minute measurement. In all seven the mark-minus-midpoint gap narrowed in its original direction. In **five of those seven** the executable book midpoint moved against the predicted side; the mark moved farther toward it. In the other two, the book moved favorably and the mark moved away. Those two hypothetical quote round trips covered costs. No recording supplied a full set of four measurable ten-minute legs at the two fixed timestamps.

| Original entry time (UTC) | Coin | Gap closure USD | Book contribution USD | Mark contribution USD | Net at executable sides USD |
|---|---|---:|---:|---:|---:|
| 05:35:35 | BTC | +0.0280 | −0.4290 | +0.4570 | −0.7375 |
| 05:35:35 | SOL | +0.0899 | −0.4545 | +0.5444 | −0.8775 |
| 05:35:35 | XRP | +0.0014 | −0.0015 | +0.0029 | −0.0078 |
| 06:05:35 | BTC | +0.0667 | +0.9742 | −0.9076 | +0.6697 |
| 06:05:35 | XRP | +0.0012 | −0.0150 | +0.0162 | −0.0213 |
| 06:35:35 | BTC | +0.0346 | −0.3690 | +0.4036 | −0.6767 |
| 06:35:35 | XRP | +0.0005 | +0.0075 | −0.0070 | +0.0012 |

Numbers are signed three-contract dollar amounts, rounded for display. Positive book contribution means the midpoint moved in the initial forecast direction. The mark contribution is positive when the mark moves toward the starting midpoint. Crossing both spreads and charging costs produces the last column. The stored evidence retains the price bounds and sequence references. Coin observations share event times and carry different dollar exposures. They cannot be added into a tradable basket. [Research design](gap_attribution_protocol.md) · [Calculator](gap_attribution.py)

## 15:25 prospective tape

At 15:25:35 through 15:35:35 UTC, the original mark strategy's LLSL direction had three contracts per coin. Net modeled at executable sides was −$1.59426 BTC, +$0.34521 ETH, −$3.07789 SOL and +$0.01626 XRP. The four-leg sum of −$4.31068 agrees with the independent endpoint replay. On BTC the signed gap **widened $2.41906**, including −$2.40286 from a rising mark. On short SOL the gap narrowed $0.16043: the mark contribution was +$2.82143 while the adverse rise in the tradable book contributed −$2.66100. Thus narrowing of the gap produced a loss on that leg. BTC's already-crossed protection and excessive spread had precluded execution at entry. This was an observed testnet quote path and produced no realized P&L. [Detailed prices and ranges](gap_attribution_1796311500.json.gz)
