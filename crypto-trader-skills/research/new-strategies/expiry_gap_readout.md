# Crypto month-end expiry offered movement, but the fixing did not predict a paying reversal

All 60 BTC and ETH month-end expiry dates from 2020 to 2024 had complete data. On 13 of them both spot prices were more than 26.7 basis points from their own Deribit fixing in the same direction. The next ten-minute BTC/ETH move had a median absolute size of **26.93 basis points**. Reversion toward the fixing captured just **1.49 basis points gross per offer on average**. Modelled fees and execution drag turned that into −16.31 basis points, or −25.22 under the registered stress.

| Direction on the same 13 development offers | Mean gross | Mean after base costs | Mean after stressed costs | Wins, gross / base / stress |
|---|---:|---:|---:|---:|
| Toward the official fixing | +1.49 bp | −16.31 bp | −25.22 bp | 4 / 4 / 3 |
| Away from the official fixing | −1.49 bp | −19.29 bp | −28.19 bp | 9 / 5 / 4 |
| Always long | +3.88 bp | −13.92 bp | −22.83 bp | 6 / 4 / 3 |

Seven of the thirteen observed moves could cover the stressed charge given perfect directional foresight. The mean absolute move was 37.35 basis points. The ten-minute horizon therefore contained measurable price movement. A gap above a known price fixing did not reliably predict which way prices would travel. Aggregate stressed returns were negative for all three orientations.

The economic rule was registered before retrieving outcomes. Deribit's monthly options expire on the final Friday at 08:00 UTC. The final price is the thirty-minute average of its USD index from 07:30 to 08:00. At 08:05 the test compared this public price with the closed 08:04 Coinbase BTC-USD and ETH-USD candles. Return was measured from the 08:06 open to the 08:16 open. Each offer required two matching directions and each gap strictly greater than the stress charge. Spot prices use actual USD pairs. Historical archive entries cannot establish how quickly a particular client received the final published fixing or what inventory dealers had to unwind. [Deribit expiry calendar](https://support.deribit.com/hc/en-us/articles/25944688876957-Contract-Introduction-Policy) · [Deribit delivery calculation](https://support.deribit.com/hc/en-us/articles/29734325712413-Settlement) · [Coinbase candle fields](https://docs.cdp.coinbase.com/api-reference/exchange-api/rest-api/products/get-product-candles)

The development rule required a positive mean return after stressed costs. That prerequisite failed, so evaluation stopped before downloading Coinbase returns or querying Delta outcomes for the 23 monthly expiries from January 2025 through November 2026. Their downside, potential fills and returns remain unknown. The figures above concern a two-asset USD spot reference with modeled costs. No four-coin portfolio or account was traded.

Replay with `python -B expiry_gap.py`; verify with `python -B expiry_gap_checks.py`. Raw verification with `--raw` checked 50 public Deribit pages and 120 Coinbase responses. A separate folder containing just the portable development inputs and scripts reproduced the exact results bytes. Results SHA-256 is `4e3f0d73634c5ef07520b351c9ce63bfaadf51172229222bb5fb2530295b8cf5`. [Frozen development requirements](expiry_gap_protocol.md) · [Independent verification](expiry_gap_checks.py)
