# Does taking a basket profit early improve net returns?

**The early exit produced four winning baskets on 20 opportunities observable under both exit methods. The original exit also produced four.** Across those 20, the earlier exit lost $37.10 after costs versus $34.71 for the original. The first ten-day block accounted for the $2.39 deterioration. In the second block the eight paired outcomes were identical. These are historical minute-price simulations. [Frozen amendment](basket_lock_protocol.md) · [Per-opportunity outcomes](basket_lock_results.json)

Across 36 fixed-entry proposals the amended method priced three early exits. Twelve potential early exits lacked an adequately active traded minute on one or more legs. In the first sequential simulated account an unknown exit suspended both policies before they could differ. In the second the early-exit account had one $0.0354 modeled winner before an unknown exit suspended it. Its sole priced basket lost $0.3579 under stressed costs. The original account priced 13 baskets in that period. Comparing a single early result to all thirteen would overstate the benefit. [Underlying fixed-entry study](account_edge_readout.md)

| UTC period | Fixed-entry proposals evaluable for the exit rule | Known amended outcomes | Known amended wins | Amended net, known only | Unresolved amended outcomes | Same clocks priced under both |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| November 11–20 | 23 | 13 | 4 | −$18.94 | 10 | 12 |
| November 22–December 1 | 13 | 8 | 1 | −$17.77 | 5 | 8 |

The strictly delayed exit avoids using the profit-triggering minute's close as a fill. An independent calculation recovered each eligible trigger from completed mark candles, checked all 12 missing exit windows, and recomputed the three priced early exits from the subsequent public trade opens. An active candle with three units of volume does not establish the quantity available at its first price. This test provides no evidence to change the demo account's exit policy. [Scorer](basket_lock.py) · [Independent check](basket_lock_checks.py)
