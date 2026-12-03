# Does the unwind after an external funding payment pay Delta trading costs?

**The four-coin rule generated 22 signals across 90 scheduled decisions. None could enter the simulated account.** On 16 signals at least one coin had no active preceding trade minute. On the other six the lowest possible initial margin at 5× was at least $131.97, above the $109.44 allocation. The account had no settled orders and its strategy win rate is undefined. [Registered design](funding_release_protocol.md) · [All decisions and accounts](funding_release_results.json)

| UTC 2026 sample | Decision times | Signals | Inactive prior | Margin veto | Ten-minute candidate wins | Candidate net mark movement | All-long net | All-reversed net | Same directions an hour later |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| October 1–15 | 45 | 17 | 11 | 6 | 1 / 17 | −$21.29 | −$16.50 | −$19.85 | −$21.39 |
| November 1–15 | 45 | 5 | 5 | 0 | 0 / 5 | −$7.26 | +$3.59 | −$2.22 | −$4.12 |

The matched marks use the same four symbols, three-contract quantities, ten-minute holding time and costs across the direction controls. Only one of the 22 candidate price movements covered those costs. Its summed markout was worse than all long in each block. Switching direction or delaying by an hour also failed to yield positive combined markouts. The exact exchange funding records fix the historical ordering of the payments. Contemporaneous delivery time, fillable bid and ask, and private fills are unknown for these simulations. [Original public funding and Delta minute responses](funding_release_inputs.json.gz) · [Existing mark-price archive](delta-basket-repeat.json.gz)

The independent check reconstructs the seven normalized observations from each coin's payment intervals, selects the sides using value cutoffs, and prices all 88 matched endpoints in decimal arithmetic. It verifies each inactive preceding minute and calculates the minimum margin before fees for each planning veto. Run `python -B funding_release.py verify` and `python -B funding_release_checks.py`. [Independent check](funding_release_checks.py)
