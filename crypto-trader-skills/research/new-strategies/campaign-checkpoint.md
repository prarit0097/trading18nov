# Delta demo strategy research · 3 December 2026 IST

The target is three independently constructed strategies with repeatable, after-cost performance on the Delta demo account. The five completed design rounds contain 15 candidates. No candidate has demonstrated that result. The project defines originality by its dated rule, source code and comparison with the studied catalogue. Unpublished strategies and all possible market rules cannot be enumerated. An observed win rate is sample evidence; any claim about future profitability needs new observations.

## What the experiments establish

| Round | Main question | Observed result |
| --- | --- | --- |
| 1 · trade candles | Do peer catch-up, failed breaks or compression predict the next ten minutes after costs? | In November, all three lost net. The funding-boundary correction excluded exact-hour entries as well as crossings. |
| 2 · trade vs mark | Does a local print lag, premium or absorption pattern clear both legs' costs? | May mark-lead earned $7.59, then lost $1.31 in June and $0.93 in July. None passed all blocks. All 90 resolved model fills reconciled. |
| 3 · passive entry | Can a better entry price overcome fees and adverse selection? | The three model accounts generated 782 resolved round-3 extension trades. Gross combined cash P&L was −$0.13, commissions $143.55, modeled exit drag $36.52 and net −$180.20. The rules sometimes use the same market events. These totals describe the experiment, not an executable portfolio. |
| 4 · executable books | Is there room to profit at the observed bid/ask with three contracts of visible depth? | Of 504 eligible historical symbol-slots, 31 had a complete 61-second window. No candidate had sufficient projected room at those decision times. The November 20 IST archive overlaps the first day of the previous four-READY study. This feasibility check is exploratory. |
| 5 · coordinated four-coin baskets | Does trading BTC, ETH, SOL and XRP as a single decision improve outcomes? | The November repeat produced nine closed rotation baskets, zero winners and −$9.49 net. Trend breadth closed five baskets with two winners and −$7.27 net, plus one unresolved basket. Common discount proposed none. |

The 24 unresolved exits in the round-3 extension all had a deadline minute with zero traded volume. The next active minute began 1–8 minutes later. Late conditional repricing by period totaled −$2.28, −$0.45 and +$1.94. Those estimates cannot establish a fill at ten minutes. Applying the current published maker rate to entry and taker rate to exit, with the historical tax and exit-slippage assumptions, still produced net losses for all three rules in both April and June in that extension. The original conservative results are preserved. [Fee sensitivity](fee-sensitivity.json) · [Late price sensitivity](deadline-sensitivity.json)

## Live evidence and execution

The December capture logs public books, marks, displayed contract sizes, exchange and receipt clocks, aggressor direction and traded quantities. The forward checker records the signal at decision time and the book again at placement time. A separate checker matches subsequent opposite-aggressor prints to the limit under a strict receipt-time cutoff. The existing live test observed two four-symbol passive quote proposals at 01:11 IST, each with four prices eligible in that snapshot. Those eight proposed orders were recorded as public observations. Account order IDs, actual filled sizes, commissions, funding and realized P&L require an authenticated exchange round-trip. Historical and public-only values must not be inserted into the demo fills ledger.

Each experiment retains its failed cases. Rules selected after seeing a period need independent future evidence. The gate for claiming profitability, the smaller controlled demo test that measures execution quality, and the account's hard exposure limits serve different purposes. Before submitting a bounded demo experiment, require a registered experimental rule and fresh four-symbol signal, verified india_testnet account, flat inventory, current per-product terms and leverage, authorized combined margin and daily loss, protected partial fills, owned-order cancellation at expiry and timed reduce-only exits. A risk preflight alone does not constitute a test result.

[Workbook with all 15 candidates](strategy-research.xlsx) · [Original workbook analysis](../workbook-analysis-2026-12-03.md) · [Passive fill diagnosis](passive-diagnosis.md) · [Book audit](book-audit.md) · [Basket repeat results](basket-repeat.json)

## Ten-minute friction and forward observations

Across 5,339 non-overlapping ten-minute four-market intervals with observable traded endpoints in six periods, the four-leg model had enough price movement to cover modeled costs in 2,116 intervals (39.63%) even if the direction of every leg was chosen with hindsight. This ceiling applies to mandatory entry on that fixed clock with deadline exits. A selective entry, bracket exit or passive execution has a different opportunity set. The three-day-block interval for modeled peer-dip net per resolved trade spanned roughly -0.24 to +0.43 USD. [Movement and cost diagnostic](move-budget.json) · [Win and expectancy uncertainty](win-uncertainty.json)

The first v2 forward placement had eight proposals across two rules. No eligible opposite-aggressor trade printed through any of their limits before expiry. All eight observation windows were covered. The exchange account had zero positions and zero orders at its authenticated check. [Sealed public receipt audit](passive-first-receipts.json) · [Controlled execution study](execution-study.md)

## External futures positioning and cross-venue quotes

Round 6 brought the tested count to 18 candidates. Its three external positioning rules used the two source workbooks, 204 verified Binance archives and four Delta testnet markets. The independent tally reconciled 35 simulated four-coin baskets and 140 legs. Large-trader divergence earned $0.041 in July and $5.35 in August at base costs. July's result became a $5.54 loss under higher costs. In September all 216 proposals exceeded the margin budget even at 5x leverage. No strategy has yet qualified. The companion workbook covers rounds 1–5; the next three candidates and their cost and coverage breakdowns are in the [round 6 results](round6-report.md).

A separate cross-venue check matched 17 symbol observations at six prospective-capture decision times. Just one timestamp had observations on all four coins. SOL's demo premium persisted through all three observable ten-minute exits, which each lost 22–26 basis points after modeled costs. There were zero simultaneous four-coin opportunities above the registered diagnostic cost allowance. [Cross-venue evidence](crossvenue-observations.md)


## Frozen probability model

Round 7 trained one four-action policy on May–July and then evaluated the frozen model on three later blocks. Its 3,720 training labels represent counterfactual actions on shared market observations. August's only settled basket lost $22.25 after costs when the simulated SOL price gapped through the stop. All 691 October proposals failed planning. Four later baskets settled for two wins and a $1.46 net loss; an unresolved exit then suspended that test account. Across seven rounds, 19 distinct candidate rules or policies have been tested, with zero verified profitable strategies. [Chronological results and probability scores](round7-report.md)

The training payoff was sensitive to five extreme positive outcomes. A post-test diagnostic capped only those gains at 200 basis points and changed the all-long stressed mean from +54.51 to −5.81 basis points. The frozen model and every original outcome are retained. New account-P&L reporting reads the private order, fill, fee and wallet journals and leaves net P&L blank for unfilled orders. [Study registration](execution-study.md)

## Executable prices and sensitivity to rare deadline prints

A separate read-only audit matched entry and ten-minute exit using observed Delta bids and asks with displayed depth, both exchange and receipt clocks at most three seconds old, and funding and model margin limits. The five-minute decision grid provided one complete basket pair, at 19:35–19:45 UTC on December 2. Even the best hindsight combination of four directions lost $0.523 after crossing the spread and paying taker fees. The one-second grid provided 328 overlapping comparisons, of which 25 allowed a positive hindsight direction. They span at most three non-overlapping ten-minute intervals. These are executable-quote estimates without order acknowledgments. [All 16 directions and their quotes](executable_ceiling.json)

For round 7 we also repriced only favorable deadline prints beyond the profit target at the registered target. The original training fit was reproduced first. Twelve modeled legs changed across the four counterfactual actions, and in ten cases the concurrent mark open had not reached the target. This alternative represents uncertainty about exit ordering and accessible liquidity. It does not establish that the bracket actually filled. The all-long training win probability stayed at 33.83%, while its day-weighted stressed mean dropped from +54.51 to −7.77 basis points. On that alternative the fitted policy stays flat in all eight states. The original five settled held-out baskets retained their P&L under the same repricing. No on-account performance was generated. [Target-pricing sensitivity](deadline-bracket-audit.json)

## Same-clock alternatives and release-driven trading

On the 64 previously settled round 5–7 basket observations, all four direction assignments could be repriced at the same clocks and original capital. Each experiment group still lost after costs when every side was reversed. For the 35 round-6 baskets, the registered signals lost $16.58, reversing them lost $29.98, always long lost $27.64 and always short lost $18.92. These are matched counterfactuals on selected settled entries, including overlapping experiments. [Matched direction audit](paired-direction-audit.json)

Round 9 reviewed 22 actual US CPI and jobs releases from the publisher's archives. The first five-minute market move exceeded its prior-week control on 12 of 16 observable paired dates. Trading the subsequent continuation produced four settled modeled baskets and a $4.55 net loss. One exit was unresolved. [Event-study coverage and controls](round9-report.md)

The exchange distinguishes the publication timestamp of a best quote from its last book-change timestamp and documents republication of unchanged L1 quotes. A sensitivity analysis admitted unchanged prices and sizes only after two fresh, matching publications on a continuous stream, with the last book update at most 15 seconds old. This expanded the five-minute-grid sample from one complete ten-minute interval to four. All 16 directions still lost in every interval. This check keeps the original rule and private order permissions intact. [Quote clock sensitivity](executable_heartbeat.md) · [Delta public-feed documentation](https://docs.delta.exchange/#ob_l1)
