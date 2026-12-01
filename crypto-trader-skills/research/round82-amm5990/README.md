# Hummingbot #5990 ETH AMM arbitrage

This replay uses the original startup, decision and sequential order methods with a 1 ETH-equivalent amount on a configured Uniswap V2 WETH/USDT and Binance ETH/USDT route. The original strategy template leaves the venue, pair and quantity blank. The upstream Binance and Balancer startup example is a unit-test fixture. Its market performance remains unmeasured. [Pinned strategy](https://github.com/hummingbot/hummingbot/tree/3351adad0a09f6a57a202219d3e52fe794672421/hummingbot/strategy/amm_arb) · [Pinned Gateway connector](https://github.com/hummingbot/gateway/tree/f23e91670781fba75eb023edecaf2d992f0918aa/src/connectors/uniswap)

The replay tests the first eligible signal in the March 1, 2026 ETH session. The model uses the next block's end state, a confirmation relay and 250 ms exchange receipt latency. The offline Gateway registry includes an explicit `ethereum-mainnet` pool entry so the connector resolves the intended pair. The pinned Gateway applies its 2% pool slippage limit. The market sell uses archived depth. Gas is estimated at the 300,000-unit cap using the same-block gas rate from a public pool transaction. No transaction or exchange order was submitted.

## Reproduction

Use Python with PyYAML. Stage the pinned Hummingbot and Gateway files and archive inputs from the [evidence report](nonpine-round82-hummingbot-amm-arb-5990.json) under the filenames specified there or read by the scripts. The Round 69 ETH quote archive and reference report go in the existing `round69/grid5978` scratch layout. The original Binance stream and depth captures are large and stay outside the repository. Use the report's source URLs and SHA-256 values to check the inputs.

```text
python acquire5990.py
python settlement_inputs5990.py
python replay5990.py
python replay5990.py amm-action5990-repeat.json
python verify5990.py
python verify_pool5990.py
python report5990.py
```

The verifier checks the two replay copies, all ten executed depth levels against raw Binance messages, both detached connector wire calls and the Decimal cash settlement. The evidence report describes the status of the modeled block and the gas calculation. The results shown in the workbook are for the closed historical replay only.
