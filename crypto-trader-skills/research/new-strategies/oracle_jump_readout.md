# Did the oracle publish a price move before the USD spot market reflected it?

**Fourteen large, same-direction BTC and ETH oracle jumps were observed. None left enough visible price difference on Coinbase to qualify for the proposed ten-minute trade.** On the best clock the smaller of the two directional price gaps was 16.89 basis points, against a 26.7-basis-point stressed cost hurdle. No strategy exit or P&L was modeled.

| September 1–2, 2026 UTC development census | Count |
|---|---:|
| BTC / ETH answer updates | 58 / 70 |
| Distinct confirmation times | 126 |
| Both most recent rounds had been confirmed within five minutes | 36 |
| Both successive answers moved in the same direction by more than 26.7 bp | 14 |
| Both USD spot closing prices still lagged in that direction | 4 |
| Both price gaps exceeded the registered cost hurdle | 0 |

For each proposal, the feature was the published oracle level divided by the latest eligible Coinbase-USD close minus one, oriented toward the price jump. Across the 14 dates and times the weaker coin's directional gap ranged from **−20.20 to +16.89 bp**, averaging **−3.53 bp**. The feature minute closed between one and 229 seconds after the later on-chain confirmation, with another full minute before modeled entry. The values describe a contemporaneous price difference; they cannot establish what prices did next.

The updates came from the Ethereum mainnet BTC/USD and ETH/USD Chainlink proxy contracts. Historical reads at both ends verified phase 7 and the same eight-decimal aggregator per asset. Routescan and an independently queried Ethereum RPC agreed on event heights, canonical origin block hashes, transaction hashes, log positions and values. The study reconstructed the previous round and treated a release as knowable only after the twelfth subsequent block under the registered chain model. A particular client's latest possible receipt time is unavailable. Oracle participant signatures were not separately reverified. [Chainlink historical-round documentation](https://docs.chain.link/docs/historical-price-data) · [Chainlink BTC/USD](https://data.chain.link/feeds/ethereum/mainnet/btc-usd) · [Chainlink ETH/USD](https://data.chain.link/feeds/ethereum/mainnet/eth-usd)

This separates two questions. There was ample evidence that the oracles reported coordinated moves. The independent USD spot tape showed insufficient residual price movement to justify the proposed entry. October 1–2 remains unopened for this mechanism, although other project studies have used those calendar dates. Native portfolio outcomes, order-book execution and fees paid remain unobserved. [Coinbase candle specification](https://docs.cdp.coinbase.com/api-reference/exchange-api/rest-api/products/get-product-candles)

The raw verifier checked 252 updates including the 48-hour prefix, 32 independent provider/coin block intervals, 478 canonical header extracts and 28 Coinbase admission candles. No exit candle request was needed. A separate clean working directory regenerated the result byte for byte. Run `python -B oracle_jump.py` and `python -B oracle_jump_checks.py`. With the original raw responses on F add `--raw` to the verifier. Results SHA-256 is `73b774eb7935f154597fd7878fdfae00825d9952a29c667d3aa5047772901400`. [Frozen protocol](oracle_jump_protocol.md) · [Portable admission receipts](oracle_jump_quotes.json.gz) · [Independent checks](oracle_jump_checks.py)
