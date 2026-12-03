# Signed BTC and ETH option premium failed the first production block

**Decision: keep this rule out of the demo strategy.** Six of 40 fixed clocks produced a signal. Production-market modeling priced all six baskets. Five signals in the first block lost $5.1674 combined after costs, while the one signal in the second block earned $1.3096. Only two baskets could be priced on the testnet and both won. The first testnet gain became a loss under the predeclared higher-cost assumption. These retrospective samples cannot establish an increased win probability.

## Four-coin basket results

BTCUSD, ETHUSD, SOLUSD and XRPUSD each used three contracts. The running account started each block with $136.80, with the existing leverage, combined margin and loss limits. The table gives USD. Stress charges 1.5 times the base fees and execution allowance. Drawdown is peak to trough at basket settlements. The running and stand-alone candidate had identical settlement counts and totals in these blocks. All values are modeled from historical minute data.

| UTC dates, 2026 | Delta market | Signals | Priced | Wins | Gross | Fees | Execution allowance | Net | Stress net | Maximum drawdown | Matched long net | Matched reverse net |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Nov 11–20 | India testnet | 5 | 1 | 1 | 1.1340 | 0.5580 | 0.2837 | +0.2923 | −0.1286 | 0.0000 | +0.2923 | −3.2101 |
| Nov 11–20 | India production | 5 | 5 | 1 | −0.8805 | 2.8419 | 1.4450 | −5.1674 | −7.3108 | 5.1674 | −6.6722 | −3.5700 |
| Nov 22–Dec 1 | India testnet | 1 | 1 | 1 | 2.0580 | 0.5470 | 0.2781 | +1.2328 | +0.8203 | 0.0000 | −2.8832 | −2.8832 |
| Nov 22–Dec 1 | India production | 1 | 1 | 1 | 2.1309 | 0.5445 | 0.2769 | +1.3096 | +0.8989 | 0.0000 | −2.9522 | −2.9522 |

Three first-block testnet baskets had no active prior minute on at least one leg. Another lacked the three-contract minimum at entry. There were no unresolved exits among the admitted baskets. Testnet mark-price-only estimates over **all five** first-block signals also lost $4.8640 after modeled costs. These marks illustrate how the modeled subset differs from the full signal sample. Orders, actual book access at those prices, and fills were not observed.

## Signal and archive coverage

At each of two fixed daily decision times we examined BTC and ETH options in two separate ten-minute intervals ending five minutes before the decision. We counted signed USD premiums on outright options with strikes within 0.05 absolute log-moneyness and 1–30 days to expiry. Each currency needed at least three eligible trades across two different instruments in each interval. A positive sign combined call buys and put sells. A negative sign combined put buys and call sells. All four signs had to agree. Signed premium expresses the reported trade direction and size. Dealer inventory, hedging and the intent of traders executing across several instruments remain unobserved. [Frozen rule](option_flow_protocol.md) · [Deribit inverse option specifications](https://support.deribit.com/hc/en-us/articles/31424939096093-Inverse-Options)

| Block | Scheduled | Eligible option prints | All four signs agreed | Opposing signs | Below evidence threshold |
|---|---:|---:|---:|---:|---:|
| Nov 11–20 | 20 | 1,313 | 5 | 9 | 6 |
| Nov 22–Dec 1 | 20 | 1,021 | 1 | 8 | 11 |

The six UTC signals were Nov 12 08:20 short, Nov 14 08:20 long, Nov 16 08:20 long, Nov 16 14:35 long, Nov 20 14:35 long, and Nov 27 08:20 short. The study used known historical dates. The five-minute embargo uses exchange trade time and gives no measurement of receipt latency at a historical trading host.

The official historical domain returned **10,958 option prints across 80 complete 20-minute currency samples**. One 1,000-record page had more data and was split into disjoint millisecond ranges. All leaf pages indicated completion. No currency sample was empty. Ascending and descending queries returned identical economic records in the four positive controls. On Nov 11, the 07:55–08:05 UTC control returned 65 BTC and 41 ETH trades from the historical service, while the main host returned zero for both. Dec 2 controls returned 116 BTC and 114 ETH records from each host. Historical availability was verified against the official archive. [Historical archive guide, page 31](https://statics.deribit.com/files/DeribitInstitutionalSetupGuide.pdf#page=32) · [Public trade fields and pagination](https://docs.deribit.com/api-reference/market-data/public-get_last_trades_by_currency_and_time)

The [option records and request hashes](option_flow_inputs.json.gz), [Delta minute paths and source references](option_flow_delta.json.gz), and [per-clock outcomes and controls](option_flow_results.json.gz) are portable. Run `python option_flow.py` to replay from those files without a network request.

Independent verification checked all 94 historical, split-page and control requests, rebuilt 160 currency/interval features, and reproduced 2,334 eligible prints, all six signals, 128 modeled leg calculations across the arms, and four portfolio paths. [Independent check](option_flow_checks.py)
