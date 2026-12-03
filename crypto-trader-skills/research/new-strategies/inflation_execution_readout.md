# Could the direction in the CPI release pay for a four-coin trade?

Of 22 official releases, 11 supplied a direction from first-published headline and core monthly CPI changes. Six called for buying and five for selling. Nine produced a tie or disagreement and two lacked the adjacent monthly data. We modeled three contracts per coin in BTC, ETH, SOL and XRP with a ten-minute maximum hold. The primary rule entered one minute after the announced embargo. Actual trader receipt times are unknown. [Frozen protocol](inflation_execution_protocol.md) · [Official release dates, initial prints and hashes](inflation_vintage_events.json) · [Extraction checks](inflation_vintage.md)

| Publication period and market | Starting cash | Directional releases | Primary baskets settled | Winners after costs | Gross P&L | Modeled net P&L |
|---|---:|---:|---:|---:|---:|---:|
| 2025 Delta testnet | $136.80 | 7 | 0 | — | — | — |
| 2025 Delta production public candles | $136.80 | 7 | 0 | — | — | — |
| 2026 through Dec 2 Delta testnet | $136.80 | 4 | 0 | — | — | — |
| 2026 through Dec 2 Delta production public candles | $136.80 | 4 | 3 | 0 | +$0.5214 | −$1.9518 |

In 2025, all seven testnet signals lacked prior recorded activity and the production account model vetoed all seven during planning. In 2026, two testnet baskets lacked sufficient entry volume, one lacked prior activity and one failed planning. For production, $1.63953 modeled commission and $0.83366 execution allowance absorbed the gross gain. The 1.5× cost case lost $3.18838. With zero settled demo baskets, the demo win rate is unknown. [Minute candles and venue-specific terms](inflation_execution_market.json.gz) · [Complete paths and controls](inflation_execution_results.json.gz)

At the same local time seven days earlier, the matched production control lost $3.95824 over the same three measurable 2026 release pairs. The real release date did better in all three pairs, yet each release trade still lost after costs. A five-minute entry delay produced one winner in three and a total loss of $0.63045. In a separate $1,000 starting-cash sensitivity, the 2025 production sample had two winners in seven and lost $7.19356. In 2026 it had zero in four and lost $10.19641, while the single settled demo replay lost $8.82930. These are hypothetical balances and candle-based outcomes.

The reproducibility checks independently rebuilt the 22 clocks, 704 Delta responses, 7,598 source candle rows, 16 year/arm/venue combinations and 336 per-leg reconstructions. They compared cached response bytes with their SHA-256 values and checked Eastern daylight-saving transitions. Four separate test cases passed. Reproduce with `python inflation_vintage.py`, `python inflation_execution.py`, `python inflation_execution_checks.py --check-cache` (requires the local raw-response cache), and `python -m unittest inflation_execution_checks`. [Independent verifier](inflation_execution_checks.py)

**Decision.** Keep this rule in research. The verified sample offers no positive after-cost production result for the primary trade and supplies no original-cash demo execution evidence. Studying earlier news execution requires observed prices at the proposed second and a separate measurement of when a trader received the release. [BLS CPI archive](https://www.bls.gov/bls/news-release/cpi.htm)
