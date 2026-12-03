# Original strategy agreement and ten-minute costs

Three observation times were registered before the December 3, 2026 evening test. The rule needed original strategies to agree on BTC and ETH before it could forecast the other markets. Four positions of three contracts each also had to cover the full stressed entry and exit cost. All times below are UTC.

| Registered time | BTC net votes | ETH net votes | Distinct voting sources | Source saved before entry | Original decision | Terminal review |
|---|---:|---:|---:|---:|---|---|
| 19:20 | 0 | 0 | 0 | 283.3 seconds | No consensus | Closed observation, zero offers |
| 19:35 | 0 | −1 | 1 | 279.0 seconds | No consensus | Closed observation, zero offers |
| 20:05 | 0 | 0 | 0 | 283.5 seconds | No consensus | Closed observation, zero offers |

The three replays checked respectively 2,247, 2,250 and 2,256 five-minute source bars per anchor over their warm-up and observation periods. Every requested interval was present. At 19:35 only strategy #4530 voted, with an ETH short. A silent strategy contributes no vote. Public market observations do not establish an account fill or a realized P&L.

After all three ten-minute windows elapsed, each decision matched its saved pre-entry record. Both venues had zero qualifying baskets, zero modeled closes, and no win-rate denominator. Removing the cost threshold alone also produced zero offers at these times because the anchors never agreed. No orders were placed. [19:20 terminal](census_forecast_1796325600_result.json.gz) · [19:35 terminal](census_forecast_1796326500_result.json.gz) · [20:05 terminal](census_forecast_1796328300_result.json.gz)

## How much movement the original strategies forecast

The model estimated these moves from 30 complete observations in 48 development consensus events, spread across 11 dates. The upper bound gives the most favorable projected result for *either* direction, after the registered cost allowance. One basis point equals 0.01% of entry notional.

| Market | Forecast move when both anchor votes are positive (bp) | Best projected result after stressed costs (bp) |
|---|---:|---:|
| BTC | +3.25 | −23.45 |
| ETH | −1.45 | −25.25 |
| SOL | +3.63 | −23.06 |
| XRP | +2.08 | −24.62 |
| DOGE | +4.51 | −22.19 |

Even the best projected result is negative for every market, at every positive entry price. Adding four positions cannot clear the cost gate with these fitted coefficients. This is a conclusion about the forecast. Individual realized price moves can be larger. The earlier December 3 holdout had five consensus events in 54 scheduled observations and zero admissions. Disabling the cost gate produced two independently measurable production-market baskets totaling −$1.19 after costs. A further unresolved exit leaves the chronological account result unknown. [Earlier holdout](census_forecast_history_readout.md)

[Registration](census_forecast_protocol.md) · [Independent verification](census_forecast_checks.py)
