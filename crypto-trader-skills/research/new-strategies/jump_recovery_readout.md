# Three spot-jump reversals, zero baskets within the trading limits

**Do not admit this rule to the demo loop.** Across 336 scheduled hourly observations on two historical weeks, spot-market jumps in at least three of the four coins met the size and volume requirements 19 times. Three reversed far enough to signal. The existing account model could enter none of the three on either Delta venue. September's two signals were profitable on reference marks, while October's one signal lost money. Historical marks supply no exchange fill prices.

## The account decision at every signal

| UTC signal | Direction on all four coins | Delta India testnet | Delta India production |
|---|---|---|---|
| 14 Sep 2026, 14:35 | Short | $126.21 minimum margin at 5× | $125.43 minimum margin at 5× |
| 16 Sep 2026, 18:35 | Long | Inactive prior SOLUSD trade minute | $120.41 minimum margin at 5× |
| 14 Oct 2026, 13:35 | Long | Inactive prior XRPUSD trade minute | $130.26 minimum margin at 5× |

The four-coin margin budget was **$109.44** (80% of $136.80). The risk check used three contracts per coin, the existing leverage and fee reserves, and the existing daily and per-leg loss limits. The candidate, reversed direction and all-long comparator each had **0 closed baskets** in both weeks and on both venues. The simulated accounts consequently had zero realized P&L and drawdown from trading. A settled-basket win rate, fees per fill, and average trade profit are undefined.

## What ten-minute reference prices showed

For each row, all directions use the same UTC entries and deadlines, three contracts each, and the mark candle's opening price. USD net charges 5.9 bp fee and 3 bp execution allowance on each side. Stress multiplies both by 1.5. These diagnostics ignore the account vetoes. The final column measures fading jumps on **different clocks** where the recovery requirement failed.

| Fixed week and market | Selected mark wins / signals | Candidate net | Candidate stress net | All-long net | Reverse net | Rejected-jump fade wins and net |
|---|---:|---:|---:|---:|---:|---:|
| Sep 14–20, demo | 2/2 | +$1.9549 | +$0.8651 | −$1.0166 | −$6.3143 | 2/9, −$5.0132 |
| Sep 14–20, production | 2/2 | +$2.0846 | +$1.0016 | −$0.8977 | −$6.4167 | 2/9, −$5.5424 |
| Oct 12–18, demo | 0/1 | −$0.9479 | −$1.5305 | −$0.9479 | −$1.3825 | 0/7, −$13.6588 |
| Oct 12–18, production | 0/1 | −$0.2503 | −$0.8243 | −$0.2503 | −$2.0457 | 0/7, −$14.7470 |

The cash limit prevented observation of feasible trades even at the best-looking September opportunities. October also failed the positive-net criterion using the reference prices. Three observations cannot distinguish a stable directional advantage from chance.

## What was tested and checked

In 64 official, checksummed Binance spot daily archives, the source provided 18,432 five-minute bars including warm-up days. Each coin's jump needed to exceed both its preceding 12-bar absolute-return median and 17.8 bp, with quote volume above its 12-bar median. At least three coins needed to jump together, and at least three of those coins had to give back half of the log-price move. Only then did the strategy fade the initial jump on all four coins. The last permissible spot observation closed five minutes before the decision. The two date ranges were chosen before extracting these features or matching their returns. They are retrospective and cannot be established pristine across the entire strategy catalogue. [Frozen protocol](jump_recovery_protocol.md) · [Binance public archive](https://github.com/binance/binance-public-data)

| Week | Hourly clocks | No qualifying majority | Majority jump, insufficient recovery | Signals | Missing input |
|---|---:|---:|---:|---:|---:|
| Sep 14–20 | 168 | 157 | 9 | 2 | 0 |
| Oct 12–18 | 168 | 160 | 7 | 1 | 0 |

An independent calculation used the geometric midpoint of the jump's opening and closing prices to verify the 50% log-return retracement. It reconstructed all 336 classifications and all three directions, rechecked the original planner and calculated the mark comparisons in decimal arithmetic. The 48 primary and 72 supplementary public Delta responses are identified by URL and SHA-256. All recorded account actions remain zero. [Fixed feature bars and archive hashes](jump_recovery_inputs.json.gz) · [Matched Delta trade and mark paths](jump_recovery_delta.json.gz) · [Original model arms and chronology](jump_recovery_results.json.gz) · [Comparison and veto evidence](jump_recovery_comparison.json.gz) · [Delta market-data documentation](https://docs.delta.exchange/#get-ohlc-candles)

Both `python jump_recovery.py` and `python jump_recovery_checks.py` replay the published evidence offline.
