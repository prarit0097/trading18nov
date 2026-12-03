# Did the signed BTC and ETH option-flow signal pay on different days?

Only November 27 produced a profitable UTC day after stressed costs on either price reference. At 08:20 UTC the short basket earned $0.82027 on the demo candle model and $0.89890 on the production model. Both venues followed the same Deribit signal. On that clock an always-long basket lost $3.29573 and $3.36290 respectively. BTC and SOL accounted for $0.80377 of the demo basket's stressed profit.

Across the two independently priced demo baskets, the candidate earned $0.69170 at stressed costs. Both were profitable at base costs. Excluding the best date leaves one demo basket at -$0.12857. All six production baskets could be priced on five dates; they returned -$6.41194 stressed, or -$7.31084 excluding November 27. The short on November 12 also beat both controls on production, but still lost $0.67300. The strategy supplied all-long signals on the three intervening signal dates.

| UTC date, 2026 | Signals | Demo baskets priced | Demo stressed USD | Production baskets priced | Production stressed USD |
|---|---:|---:|---:|---:|---:|
| Nov 12 | 1 | 0 | Unknown | 1 | -0.67300 |
| Nov 14 | 1 | 0 | Unknown | 1 | -1.50021 |
| Nov 16 | 2 | 1 | -0.12857 | 2 | -1.48573 |
| Nov 20 | 1 | 0 | Unknown | 1 | -3.65190 |
| Nov 27 | 1 | 1 | +0.82027 | 1 | +0.89890 |

The original experiment had 40 decision clocks and 10,958 archived options prints across the two currencies. Four matching signed-premium observations were needed for one four-coin proposal. Six clocks qualified. The candle model required three contracts each on BTC, ETH, SOL and XRP, sufficient margin on $136.80, risk limits and a protected ten-minute hold. It charged 5.9 basis points of fees and 3 basis points of execution allowance on each side, multiplied by 1.5 in the stressed column. The four unpriced demo offers lacked planning activity or opening volume. The November 16 demo figure covers the one priced basket on that date. Return sums use only priced baskets. Neither the option exchange's trade timestamps nor Delta's minute candles establish actionable four-market liquidity or account fills.

This audit examines the already-published outcomes of the original rule. It provides no independent forward dates. Matched long and reverse comparisons share the same clocks; on a short candidate clock both controls take the same long side. The one profitable calendar date accounts for the apparent two-venue confirmation.

Run `python -B option_flow_days_check.py` to verify the per-day result, matched controls, recorded reserve checks, contract volumes, numeric costs and equality of candidate outcomes across standalone and chronological models. Run `python -B option_flow_checks.py --portable` to independently validate all saved options observations and Delta protected paths. [Original experiment](option_flow_readout.md) · [Registered diagnostic](option_flow_days_protocol.md) · [Per-clock and per-coin results](option_flow_days_results.json.gz)
