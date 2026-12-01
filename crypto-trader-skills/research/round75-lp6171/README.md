# GammaSwap #6171 WETH/USDC full-range LP hedge

Public chain events link the LP mint and gauge stake to a same-wallet GammaSwap straddle covering 98.656% of the matched size. The hedge was liquidated before full LP redemption. The receipts confirm the received reward, paid gas and residual balances. The report presents received token flows at their receipt marks and values uncollected assets separately. [Published equal-size recipe](https://academy.gammaswap.com/chapter-4-how-to-hedge-il-full-range) · [Verified lifecycle](nonpine-round75-gammaswap-full-range-6171.json)

Run `python verify_round75_gammaswap_6171.py` from this directory. The verifier recalculates balances, actual transaction costs and the two evaluated portfolios from the checked compact evidence. The earlier [Round 69 replay](../nonpine-round69-gammaswap-il-6171.json) includes distinct hypothetical cases. This report covers one observed near-size lifecycle, with source intent and frequency unverified.
