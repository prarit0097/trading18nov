# Round 9 · CPI and jobs release continuation

**The first five minutes moved more on release days, but entering afterward lost money in both periods.** On the 16 dates with complete paired mark observations, the event's four-coin median absolute move exceeded its control on 12. Only four event baskets had complete, affordable modeled outcomes. Their combined gross was −$1.22. After $2.21 of estimated fees and $1.12 of execution drag, net was −$4.55. One basket earned a cent. The August 7 basket has an unknown outcome and contributes nothing to these settled-only totals. The evidence does not support positive expectancy or promotion.

| Fixed-capital result | January–June | July–December 2 |
|---|---:|---:|
| Verified releases | 12 | 10 |
| All eight decision inputs present and trades active | 5 | 9 |
| Signals | 3 | 5 |
| Minimum-margin vetoes | 0 | 3 |
| Opened with unresolved exit | 0 | 1 |
| Settled baskets / net winners | 3 / 1 | 1 / 0 |
| Gross | −$1.30 | +$0.08 |
| Fees / assumed execution drag | $1.64 / $0.84 | $0.57 / $0.29 |
| Net / stressed net | −$3.78 / −$5.02 | −$0.77 / −$1.20 |
| Mean net per settled event basket | −$1.26 | −$0.77 |
| Paired settled controls / mean control net | 3 / −$2.11 | 1 / −$0.25 |
| Mean paired event less control net | +$0.85 | −$0.52 |
| Dates with all four marks on event and control | 6 | 10 |
| Median first-five-minute motion, event / control | 22.19 / 10.10 bp | 31.44 / 14.25 bp |
| Event motion greater than control | 4 of 6 | 8 of 10 |

The return comparison uses the event's direction for all four legs on a previous same-weekday, same-Eastern-clock day. Other news could occur on a control day. Removing control dates that themselves had an enrolled release produced two shared controls for the motion analysis, March 27 and August 28. The 16 motion comparisons are dependent. The four settled return pairs each use a distinct control day. The rule required ten settled pairs in each period. Neither reached that minimum.

## Verified clock and historical scope

The BLS archives contained eleven eligible CPI releases and eleven Employment Situation releases, including January releases for December 2025. Each individual bulletin gave an 8:30 a.m. Eastern embargo time. Employment and CPI dates in February were February 11 and 13 respectively. July employment was released on Thursday, July 2. The March 11 and November 6 releases fell across a daylight-saving clock change from their controls, so their UTC times differ by one hour from the matched prior week. The study uses the official embargo clock. Actual wire delivery and exchange reaction timestamps were unavailable. The full 22-row register stores each individual official URL and the verified header. [BLS CPI archive](https://www.bls.gov/bls/news-release/cpi.htm) · [BLS employment archive](https://www.bls.gov/bls/news-release/empsit.htm) · [Release register](round9-bls.json)

The public Delta India testnet capture covers 42 distinct twenty-minute windows with 940 of 1,344 possible five-minute trade and mark candles. None of the six January–March release windows had the initial four marks or trades. XRP's May 8 opening signal bar and all four July 14 opening trade bars were missing. Retaining the dates in the denominator gives 14 evaluable releases out of 22. These historical periods overlap earlier work. The fixed later split is a chronological test on reused history. [Public Delta candle endpoint](https://cdn-ind.testnet.deltaex.org/v2/history/candles) · [Raw capture](round9-delta.json.gz) · [Frozen design](round9-protocol.md)

## Eight trigger decisions

| Release date | Event | Four-leg side | Modeled event net or disposition | Matched control net or disposition |
|---|---|---|---:|---:|
| April 3 | Employment | Short | +$0.01 | −$4.01 |
| June 5 | Employment | Short | −$2.66 | −$0.72 |
| June 10 | CPI | Long | −$1.13 | −$1.61 |
| July 2 | Employment | Short | −$0.77 | −$0.25 |
| August 7 | Employment | Short | SOL exit unobservable | Trade input unavailable |
| September 4 | Employment | Short | $125.38 minimum margin | Planning veto |
| September 11 | CPI | Long | $124.09 minimum margin | Planning veto |
| November 10 | CPI | Short | $109.50 minimum margin | Planning veto |

The margin allowance was $109.44 on $136.80 fixed cash, four markets with three contracts each. The November event exceeded it by just over six cents. The four settled baskets used modeled planning margin of $99.83–$108.15 and combined planned loss of $7.51–$8.39. No account balance, position or actual fill was involved. On August 7 SOL traded in the entry and next five-minute bars but recorded zero volume in the deadline bar. The other three exits cannot determine the complete basket outcome. [Event-level records and leg cash flows](round9-results.json)

The entry and deadline prices use trade-candle opens. Trade volume anywhere within a five-minute candle only establishes trading somewhere in that interval. Candle opens do not establish simultaneous quotes, an immediate fill of three contracts, available size, or a timely ten-minute close. The mark depends in part on local market behavior. Costs and instrument metadata are modeled using the fixed November 18 product snapshot across dates. Results use a fresh cash illustration per release, so totals sum observations and cannot describe the drawdown of a continuously running account.

## Reproduction

From this directory, run `python -B round9_replay.py` for the event records and `python -B round9_verify.py` for the offline checks. The checks cover DST and control collisions, direction confirmation, the exact cost threshold, missing/zero-volume inputs, source replay, and independent settlement arithmetic for every leg of all eight settled event/control baskets. The capture SHA-256 is `5735f6e29bb6d6f764af64d48ceaa763b5396291acd4fbea52d6b658c75e2b53`. The results record input and model version hashes. [Replay](round9_replay.py) · [Collector](round9_collect.py) · [Checks](round9_verify.py)

For Windows Python environments without an IANA time-zone database, install the verified `tzdata==2025.1` package to reproduce the New York release and control clocks. The research uses the Eastern time shown in each publisher header.
