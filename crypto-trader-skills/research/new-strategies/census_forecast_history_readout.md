# Can agreement across original strategy entries clear ten-minute costs?

The fit used 30 of 48 development consensus events with prices on all five markets, across 11 UTC dates. The five absolute forecasts ranged from 1.45 to 4.51 basis points. The cost threshold is approximately 26.7 basis points for a ten-minute round trip under the registered stress model.

The frozen rule cannot admit a basket under this fit. Let r be the absolute fitted move and c = 0.001335 the stressed cost rate applied to both sides' notionals. The largest possible net projection per unit of entry notional is r − c × (2 − r), because a short position's projected exit has the smaller notional. That bound is negative on every coin, from −25.25 to −22.19 basis points. Any sum of four such legs is also negative. We independently reconstructed every daily average, fitted median and ranked holdout forecast from the published inputs.

| December 3 fixed 00:00–18:00 UTC holdout | Clocks |
|---|---:|
| Total | 54 |
| No anchor consensus | 49 |
| Consensus, forecast below stressed cost | 5 |
| Candidate admissions | 0 |

As a diagnostic, omitting the cost gate exposed five candidate-direction opportunities. The historical demo lacked usable planning-minute prices on all five. The production price reference had two modeled standalone closes, one winner, and **−$1.19** net combined. A third admitted exit was unresolved. The sequential production model therefore has unknown terminal P&L. These are public price simulations. The three preregistered future observations remain separate.

[Registration](census_forecast_protocol.md) · [Development fit](census_forecast_fit.json.gz) · [Historical results](census_forecast_holdout.json.gz) · [Independent gate audit](census_forecast_gate_audit.py)
