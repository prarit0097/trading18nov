# Hummingbot #5980 LP rebalancer

This replay uses an exact Base Uniswap v3 WETH/USDC pool and the pinned price and bounds methods. The model polls every 60 seconds with single-sided 50 USDC-equivalent liquidity clips. It checks historical price and tick state, reconstructs fee growth in each active range, and values withdrawn tokens at the replay's exit marks. Gas estimates include attempted mints that did not create liquidity. The final close withdraws any remaining active position at the declared terminal time. [Detailed scope and evidence](nonpine-round74-hummingbot-lp-rebalancer-5980.json)

Run `python verify_round74_hummingbot_5980.py` from this directory with Python 3.11 or newer. It reconstructs the reported fees, gas costs, capital changes and drawdown across 31 closures. It also checks the published workbook inputs. Token values remain marked in USDC after withdrawal. The model does not liquidate the held tokens into one settlement currency.
