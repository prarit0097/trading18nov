# Independent options-flow and execution check

The archived Deribit responses contained 10,958 distinct currency/trade IDs across 80 currency-and-clock queries covering 40 decisions. Splitting at each ten-minute boundary yielded 160 currency intervals. Of the original prints, 2,334 qualified; six decisions had the same signed USD premium direction in all four currency/interval cells. The first period produced 5 signals in 20 decisions and the second produced 1 in 20. Only historical economic fields were used, with the final interval ending five minutes before each decision.

The source audit covered 94 requests including pagination and controls. It verified currency, option kind, explicit historical retrieval, ascending or descending order, inclusive millisecond bounds, original body hashes and the full split tree down to responses with no remaining page. It compared raw rows to the archived portable fields and tested duplicate records. Calls bought and puts sold contribute positive signed premium. Puts bought and calls sold contribute negative signed premium. USD premium is traded amount times inverse option price times the underlying index USD price. Expiry is measured at the exact 08:00 UTC maturity and the print's own time; log-moneyness was independently checked using decimal exponentiated ratio bounds. The control dated Nov 11 retrieved 65 BTC and 41 ETH prints from the archive versus zero on the ordinary host. The Dec 2 control returned 116 BTC and 114 ETH prints on both. Both sort directions agreed on trade identity and economics. [Deribit public trade history](https://docs.deribit.com/api-reference/market-data/public-get_last_trades_by_currency_and_time)

| Block | Venue | Net wins / priced | Other signals | Gross USD | Fees USD | Execution allowance USD | Net USD | Stressed net USD |
|---|---|---:|---|---:|---:|---:|---:|---:|
| Nov 11–20 | Production | 1 / 5 | 0 | −0.8805 | 2.8419 | 1.4450 | −5.1674 | −7.3108 |
| Nov 11–20 | Demo | 1 / 1 | 3 inactive previous minutes, 1 insufficient entry | +1.1340 | 0.5580 | 0.2837 | +0.2923 | −0.1286 |
| Nov 22–Dec 1 | Production | 1 / 1 | 0 | +2.1309 | 0.5445 | 0.2769 | +1.3096 | +0.8989 |
| Nov 22–Dec 1 | Demo | 1 / 1 | 0 | +2.0580 | 0.5470 | 0.2781 | +1.2328 | +0.8203 |

The independently checked first-block production reverse lost $3.5700 against the candidate's $5.1674 loss. The later production candidate beat both controls on one observation. Each venue comparison reset simulated cash to $136.80 per standalone opportunity; the chronological model was also verified. Four account/venue block paths and 128 candidate/control leg outcomes were reconciled to underlying candle prices, fee schedules, reserves, exposure and source replies. The observed results do not meet the registered requirement for positive and superior performance in both blocks. [Protocol](option_flow_protocol.md) · [Historical results](option_flow_results.json.gz) · [Independent checker](option_flow_checks.py)

