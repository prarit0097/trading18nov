# An earlier portfolio exit increased the win count and the loss

Applying the existing delayed profit-taking rule to exactly the same 62 R6 production entries increased the number of winners from **21 to 24** (33.9% to 38.7%). Net P&L fell from **−$40.88 to −$42.11**. Nine exits improved and seven worsened. Three losing baskets became winners, but the total gain from the improvements was smaller than the dollars lost on the worsened exits. The models used a completed mark candle to generate the exit decision and an additional full minute before execution. Actual fills remain unobserved. [Frozen transfer](r6_exit_lock_protocol.md) · [Per-offer prices, timing and results](r6_exit_lock_results.json.gz)

| Production chronological comparison | Original | Earlier exit |
|---|---:|---:|
| Closed baskets | 37 | 38 |
| Winners | 13 | 16 |
| Net after both fees and execution allowance | −$23.16 | −$24.19 |
| Net at 1.5× modeled costs | −$37.79 | −$39.21 |
| Maximum closed-equity drawdown | $23.84 | $24.19 |

On the first seven dates the earlier exit lost $40.20 over 47 standalone baskets versus the original $38.92 loss. On the next seven dates it lost $1.91 over 15 versus $1.96 for the original. The early close triggered and executed 16 times on production. On native testnet it triggered six times, but only three of the early exits had sufficient volume. Both policies had 14 known outcomes and nine unresolved exits; only 12 completed on the same clocks. On those 12 each won three, and early closing lost $13.90 versus $12.73. The apparently smaller loss across all 14 known outcomes compares different samples.

**Decision.** Keep the original demo pilot unchanged. Increasing the fraction of winning baskets did not establish a positive expectancy. [Implementation](r6_exit_lock.py) · [Independent mark/price and chronology checks](r6_exit_lock_checks.py)
