# Would a five-minute exit improve the original BTC and ETH signals?

The shorter timeout reduced total modeled loss, but it also reduced the number of winners. On the same 493 complete paths, the five-minute demo model lost **$115.52 after costs**, compared with **$123.18** at ten minutes. It returned 81 winners instead of 116. Production lost $115.57 and $119.57, respectively. Higher costs kept all four results negative. These price histories were already used in this research and provide development evidence.

| Price reference | Exit rule | Gross USD | Fees USD | Execution allowance USD | Net USD | Stressed net USD | Net winners |
|---|---|---:|---:|---:|---:|---:|---:|
| Delta demo | Fixed 5 minutes | −3.01 | 74.58 | 37.92 | −115.52 | −171.77 | 81 / 493 |
| Delta demo | Fixed 10 minutes | −10.69 | 74.57 | 37.92 | −123.18 | −179.43 | 116 / 493 |
| Delta demo | Best earlier minute in hindsight | +96.92 | 74.60 | 37.93 | −15.62 | −71.89 | 172 / 493 |
| Delta production | Fixed 5 minutes | −3.05 | 74.59 | 37.93 | −115.57 | −171.82 | 76 / 493 |
| Delta production | Fixed 10 minutes | −7.07 | 74.58 | 37.92 | −119.57 | −175.82 | 117 / 493 |
| Delta production | Best earlier minute in hindsight | +89.04 | 74.61 | 37.94 | −23.51 | −79.78 | 171 / 493 |

The earlier-minute ceiling chooses each venue's best stressed result after seeing minutes one through nine, while keeping the original side and taking every complete opportunity. Even that choice lost on both venues. In 85 paths a single earlier minute would have paid stressed costs on both venues. In 32 of those paths the original ten-minute result was nonpositive on at least one venue. These 32 outcomes can motivate a separately frozen exit feature combined with entry selection. They offer no evidence that the winning minute was identifiable before expiry, or that the same position could have filled.

The original 870 source opportunities produce 736 distinct period/market/clock/side combinations. Among those, 622 had the original matched deadline and 493 also had all intervening minute opens on both venues. Of the 129 deadline-only combinations, 111 were ETH and 18 BTC. Complete-path figures can therefore favor more active markets. The model preserves three contracts, original entry risk admission, 5.9 bp commission and 3 bp execution allowance each side, and the funding exclusion. It uses minute opens without actual bracket fills or wallet effects. Opportunities can overlap and absolute totals are standalone price outcomes. No account order or realized account P&L was generated.

An independent review reconstructed entries from the original source ledger, recomputed both-side reserves with tick rounding, and reproduced all 168 economic output fields with rational arithmetic. It separately reproduced the complete-path and earlier-exit counts.

[Before-run specification](census_exit_room_protocol.md) · [Results by UTC block and coin](census_exit_room_results.json) · [Replay](census_exit_room.py) · [Original census](openlot_census_readout.md)
