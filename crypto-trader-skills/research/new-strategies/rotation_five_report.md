# Could adding DOGE improve four-market eligibility?

The frozen rotation admitted **0 of 18** archived decision times. The fixed four-market comparison also admitted **0 of 18** under the same 24-positive-bar requirement. At 12 clocks exactly two of the five markets had qualifying histories; at six clocks only one did. Each of the five possible four-coin combinations failed its own history gate. The additional five-product snapshot at 00:56:25 UTC on December 3 also admitted neither basket. This study found no observed eligibility gain. No cohort reached the margin or P&L stage. [Decisions and gate counts](rotation_five_results.json)

| Positive volume in all 24 preceding completed bars | Historical qualifying clocks / 18 | December 3 snapshot |
| --- | ---: | --- |
| BTCUSD | 18 | 24/24 positive |
| ETHUSD | 12 | 23/24 positive |
| SOLUSD | 0 | 18/24 positive |
| XRPUSD | 0 | 19 of 24 timestamps present |
| DOGEUSD | 0 | 23 of 24 timestamps present |

The contemporaneous Delta India testnet public products identified live linear perpetuals with contract values of 0.001 BTC, 0.01 ETH, 1 SOL, 1 XRP and 100 DOGE. After collecting the completed candle histories, the observer fetched five books in parallel and judged them at one local decision time. All five had at least three contracts on both sides. BTC, ETH and SOL had exchange-update ages of 4.13, 3.14 and 3.82 seconds. XRP and DOGE passed the three-second quote test with ages of 0.80 and 2.76 seconds. The observation was 85 seconds after the 00:55 five-minute boundary and serves as a public eligibility snapshot, not a registered timed R6 entry. [Public product, book and candle receipts](rotation_five_receipts.json)

For the historical comparison, the four original symbols use their actual contemporaneous product snapshots, bars, books and decision timestamps. The DOGE endpoint supplied 41 historical five-minute candles, fetched after the period. Its contract multiplier in this historical sensitivity comes from the current product snapshot. No contemporaneous historical DOGE book was available. Ranking turnover is approximated by multiplying each closing price by reported volume and contract value, as in the project's existing planner; no turnover ranking between four eligible symbols occurred in these observations. Positive-volume screening needs no multiplier assumption.

This registered study required positive volume on all 24 consecutive candles, a stronger activity requirement than the divergence rule's positive final candle. Its result applies to that specific liquidity filter. A shorter or more tolerant filter would be a different research question. All five combinations use the same three-contract joint planner, fees, margin budget and risk calculation. Two fixture checks separately exercised passing baskets, a stale or missing DOGE book, omission of inactive or incomplete histories, and rotation selection before quote eligibility. [Registration](rotation_five_protocol.md) · [Replay](rotation_five.py) · [Fixture verification](rotation_five_checks.py)

Run `python -B rotation_five.py` with the sealed public input file and original local 18-clock capture to rebuild the result. Run `python -B rotation_five_checks.py` for fixtures. The original private account study and its approved four-product scope remain separate.
