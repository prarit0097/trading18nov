# Volatility direction and first eligible four-coin quote

The 06:05 UTC discovery pairs a previously recorded direction with an entry method chosen for this comparison after seeing its return. Three later clocks use a rule fixed before their outcomes. Each confirmation needs a separately witnessed selection, a risk-admissible four-book entry and a measurable exit 600 seconds later. Only exchange fills and associated fees/funding could establish actual account profit.

| UTC slot | Role | Direction (BTC/ETH/SOL/XRP) | Quoted entry / exit UTC | Gross USD | Fee USD | Execution allowance USD | Net USD | Net at 1.5x expenses |
| --- | --- | --- | --- | ---: | ---: | ---: | ---: | ---: |
| [06:05:00](vol_queue_1796277900_results.json) | discovery | SSSS | 06:05:38 / 06:15:38 | +2.87880 | +0.50180 | +0.25515 | +2.12184 | +1.74336 |
| [06:20:00](vol_queue_1796278800_results.json) | confirmation | SSSS | 06:20:33 / 06:30:33 | Unpriced | Unpriced | Unpriced | Unpriced | Unpriced |
| [06:35:00](vol_queue_1796279700_results.json) | confirmation | unknown | 06:35:33 / 06:45:33 | Unpriced | Unpriced | Unpriced | Unpriced | Unpriced |
| 07:05:00 | Confirmation | Owner paused before capture; unobserved | — | — | — | — | — | — |

Each price interval includes the relevant contract multipliers, three contracts per product, full quoted spread and estimated per-side expenses. For a missing or rejected basket the result remains unpriced. The base and stress columns retain observed-price uncertainty where applicable. Book data do not establish execution or an exchange-internal protective trigger.

[Frozen rule](vol_queue_protocol.md) · [Source direction from completed candles](vol_forward_protocol.md) · [Four-book method](quote_queue_protocol.md) · [Discovery accounting](vol_queue_1796277900_costs.json)
· [06:20:00 per-leg accounting](vol_queue_1796278800_costs.json)
· [06:35:00 per-leg accounting](vol_queue_1796279700_costs.json)
