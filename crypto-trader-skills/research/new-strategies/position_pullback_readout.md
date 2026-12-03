# A price pullback after the positioning signal did not reliably cover costs

The rule accepted 43 of 328 original divergence proposals. Before each entry the signed four-coin portfolio had first risen for twenty minutes, then fallen by more than estimated round-trip costs over ten minutes. The last input candle closed at least five minutes before the decision. Testing kept all four original directions, dates and cost assumptions. The historical unfiltered results were already known. [Frozen rule](position_pullback_protocol.md) · [Lagged feature vectors and sources](position_pullback_features.json.gz)

| Period | Selected / original offers | Production wins / priced | Production net | Production stressed net | Testnet wins / priced | Testnet known net |
|---|---:|---:|---:|---:|---:|---:|
| July | 4/29 | 2/4 | −$0.53605 | −$2.24138 | 0/2 | −$5.20293 |
| August | 33/237 | 1/2 | +$6.53406 | +$5.64519 | 1/2 | +$6.68353 |
| Nov 19–Dec 2 | 6/62 | 2/6 | −$4.25495 | −$6.59647 | 0/1 | −$0.78554 |

Only two of the 33 August selections were affordable on each venue. Always-long on those same two production entries returned +$8.35902. Earlier rows used five-minute bracket simulations; the later row used one-minute traded and mark data. In July testnet also had one unobservable entry and one unobservable exit. In the latest testnet block three selected signals lacked active prior trade and two lacked entry volume. Every selection preceded consideration of these outcomes. No period qualified this modification for an account experiment.

The [results](position_pullback_results.json.gz) include rejected offers, costs, stressed profits, dates, side counts and matched controls. An [independent implementation](position_pullback_checks.py) rebuilt all 328 selections using exact rational arithmetic, checked the original July/August input ZIPs, and reproduced the reference costs and sign distributions. The main [replay](position_pullback.py) runs offline on portable features and the registered market observations. There were no account orders.
