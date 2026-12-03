# The first R6 opportunity rarely had a measurable demo outcome

Over 14 dates, 12 produced at least one public signal. Choosing solely the earliest public signal on each date gave **one measurable winner of +$0.50093, one admitted basket with an unknown exit, and ten offers that failed activity or entry-volume checks**. The first offer across the entire period was the unresolved New York basket on November 19. A live experiment with one shared cohort allowance cannot count later favorable offers as though that first trade had already settled. [Decision chronology](r6_first_offer_results.json) · [Original pilot](round6-execution-study.md)

| Daily selection | Offers selected | Failed activity / volume | Admitted | Known winners / settled | Known net | Possible past win fraction among admitted |
|---|---:|---:|---:|---:|---:|---:|
| First public signal, either session | 12 | 10 | 2 | 1/1 | +$0.50093 | 50–100% |
| First eligible using strictly prior minute and portfolio planning | 12 | 7 | 5 | 2/3 | +$0.38818 | 40–80% |
| First London signal | 4 | 4 | 0 | — | — | Undefined |
| First New York signal | 11 | 8 | 3 | 1/1 | +$0.50093 | 33.3–100% |

These are separate per-date counterfactuals with overlapping observations. The 14-day account study includes nine unresolved exits among 23 admitted independent baskets altogether. Four of the 14 with complete results won, for −$12.41589. Consequently the fraction of past winners among the 23 could be as low as 4/23 (17.4%) or as high as 13/23 (56.5%) without further price evidence. The nine unresolved baskets would have to average +$1.37954 after costs merely to break even across the 23. This arithmetic does not bound dollar outcomes or establish future win probabilities.

The independent implementation rebuilt each selection from only available evidence before the current entry. November 28 and 29 had no public signal. No result here was an account fill. [Protocol](r6_first_offer_protocol.md) · [Implementation](r6_first_offer.py) · [Independent checks](r6_first_offer_checks.py)
