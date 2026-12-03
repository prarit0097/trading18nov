# Win fractions among admitted four-coin baskets

The following bounds cover the three rules' original historical signal times across the two November blocks. Every admitted basket contributes one to the denominator, including baskets with missing exits. A strategy's decision to skip or a risk veto contributes zero admissions. Each policy was assessed independently and began each clock with the same $136.80 research balance. In this sample the long-only policy and each candidate happened to admit exactly the same clocks.

| Rule | Venue | All offers | Both admitted | Exit measurable | Candidate positive / admitted | All-long positive / admitted |
|---|---|---:|---:|---:|---:|---:|
| Post-shock recovery | Demo | 45 | 14 | 7 | 0–7/14 (0–50.0%) | 1–8/14 (7.1–57.1%) |
| Post-shock recovery | Production | 45 | 45 | 44 | 3–4/45 (6.7–8.9%) | 9–10/45 (20.0–22.2%) |
| BTC print disagreement | Demo | 9 | 1 | 1 | 1/1 | 1/1 |
| BTC print disagreement | Production | 9 | 9 | 8 | 1–2/9 (11.1–22.2%) | 1–2/9 (11.1–22.2%) |
| EUR and tokenized gold | Demo | 1 | 0 | 0 | Undefined | Undefined |
| EUR and tokenized gold | Production | 1 | 1 | 1 | 0/1 | 1/1 |

These are identification bounds on a set of observed clocks. They carry no sampling confidence level. The BTC print rule's one demo winner equals 100% among admitted baskets and 11.1% across all nine offers. The recovery comparison has 3/44 versus 9/44 on production when restricted to fully measurable exits. Selecting only settled baskets can remove cases whose payoffs differ systematically from the measurable ones.

### The missing XRP exit

For recovery on production, treating the two policies' unmeasured payoffs separately gives a difference of −7 to −5 wins on 45 offers. On the one missing pair, both policies held the *same long XRPUSD leg*, with the same three contracts, entry clock, market series, taker cost assumption, mark-trigger logic and ten-minute deadline. Neither policy changed any leg after opening. The missing executable exit was at the same deadline. Other legs cannot change this leg's conditional cash flow under this basket model.

The measurable BTC, ETH and SOL legs sum to −$0.03781515 for recovery and −$1.70881515 for all-long on that clock. Whatever dollar payoff is assigned to their shared missing XRP leg, the difference is **+$1.671**. That pair contributes zero or one extra win for recovery. With the 44 complete pairs, the resulting historical win difference is **−6 to −5 wins** (−13.33 to −11.11 percentage points) and the total relative P&L is **+$3.67685073** after modeled costs, or +$3.676876095 under stress. These relative dollars assume identical execution of the shared leg. Absolute returns and realized exchange prices remain unknown.

The same condition applies to three demo recovery observations with a shared unresolved SOL long. The resulting demo win-difference range is −6 to +5 on 45 offers, inside the conservative −8 to +6. Other unresolved demo legs have contrasting sides, so the full relative dollar total remains unknown. This refinement does not tighten the BTC print or EUR/gold comparisons.

**Timing matters.** Signals and prior-minute planning preceded modeled entry. The economic admission audit additionally used the completed entry minute's volume to support a three-contract fill at its open. That volume was unknown at the open. The exit check likewise used realized exit-minute volume. Public candles establish historical plausibility, not a fill or a deployable real-time rule. These matched-time comparisons evaluate direction conditional on the rule's own offer times, and the study windows and coins overlap.

The verifier reconstructed each rule's original signal times from its reduced inputs. It independently risk-checked the candidate and the all-long policy on every offer, replayed leg pricing and brackets, and matched the published status counts, cash differences, all-offer bounds and zero-offer periods at baseline and stressed costs. Run `python -B offer_comparison_checks.py` in the research directory. [Verifiable results](offer_comparison_checks_results.json)
