# Reversing the weakest breakout leg reduced returns on the risk-checked baskets

**Keep this rule out of demo trading.** At the seven fully observed four-coin baskets that also met the registered standalone reserves, the weakest-coin inversion produced **0/7 profitable baskets and −$4.35723** using the original fill prices as hypothetical short endpoints. The actual all-long baskets won **2/7 and lost $2.75823**. On two later five-day native demo market blocks the candidate also lost more than the all-long control on the identical 29 and 23 priced opportunities. [Ledger protocol](ledger_polarity_protocol.md) · [Later-market protocol](ledger_polarity_transfer_protocol.md)

### What was available at the decision

The account staged 372 original three-contract long intents in 93 four-coin rosters before attempting the first order in each basket. The original Trades sheet and 418 fills reconcile to 209 verified long legs. The research ranks all **four planned coins** by their most recent completed five-minute close divided by that coin’s previous 20-bar high. It shorts only the lowest ratio and leaves the other three long. It also evaluates inverting the highest ratio. Names, sizes and ranks come from the original intents. The rank therefore never depends on which coins were later filled. The workbook and local records were read without placing orders. [Audit program](ledger_polarity_checks.py)

Of 93 attempts, 28 filled no legs, five filled one, ten filled two, sixteen filled three, and 34 filled all four. The four ranks were usable at 88 attempts. Three lacked a signal and two had a stale or unclosed signal. Only 33 of the 34 fully filled baskets had four valid ranks. All five standalone side portfolios (long-only plus each possible single-coin inversion) passed the $136.80, 80% margin and original risk model on 19 of the 88 ranked attempts. Only seven of the 19 also had all four actual long fills. Margin alone explained all 69 common-reserve vetoes, including 26 fully priced baskets. The standalone starting balance and empty daily-loss budget are assumptions; the observed historical long portfolio traded with its own actual account state.

### Original ledger comparison

| Same baskets and fill timestamps | Baskets | Actual all-long wins / net | Short weakest wins / model net | Short strongest wins / model net |
|---|---:|---:|---:|---:|
| All four originally filled, valid ranks | 33 | 8 / −$14.52157 | 5 / −$13.55557 | 6 / −$16.11984 |
| Earlier 46 attempts, priced subset | 13 | 4 / −$5.56170 | 4 / −$6.15570 | 2 / −$5.73270 |
| Later 47 attempts, priced subset | 20 | 4 / −$8.95987 | 1 / −$7.39987 | 4 / −$10.38714 |
| All signed reserves pass, all four filled | 7 | 2 / −$2.75823 | 0 / −$4.35723 | 1 / −$2.51750 |

The seven jointly risk-checked baskets all occurred in the later half. Weakest-coin inversion lost $1.49250 gross, carried $2.86587 of recorded commission and +$0.00114 of modeled signed funding. Its five winning legs out of 28 combined into zero basket wins. It lost $4.42739 when using mirrored mark movement while retaining the original mark-to-fill difference, and $4.81221 after adding 3 bp per side on the switched leg to the original-endpoint model. [Aggregate ledger results](ledger_polarity_results.json)

Across all 33 matched baskets the weakest was BTC seven times, ETH nine, SOL six, and XRP eleven. Reassigning those same inversion counts within each exact roster and chronological half had mean expected net −$15.15449 versus the observed model’s −$13.55557. The difference was +$1.59892, with two-sided within-stratum permutation diagnostic 0.451. In the seven reserve-passing baskets the exposure-matched expectation was −$2.91398. The candidate underperformed it by $1.44325 (permutation diagnostic 0.225). These are exploratory single-day comparisons and rely on within-stratum exchangeability.

All realized fees and times come from original longs. Short-side IOC acceptance, spread at exit, queue, actual margin, funding posting and bracket path were never observed. The first-to-last opening fills were up to 7.16 seconds apart among the 33 complete ranked original baskets. A fully filled original long basket does not establish that a simultaneous differently signed basket could be filled at those prices.

### Post-ledger historical transfer with signed stops and targets

Both November 2026 blocks followed the final ledger close. This new rule was fixed before replay. Other studies had already used the underlying archives, so neither block is a prospective live trial. There were 720 fixed clocks, 536 signals and 52 baskets with complete protected outcomes for all three policies. Observations use native Delta demo candles, 5.9 bp commission plus 3 bp additional cost per side, a ten-minute deadline and three contracts in each of BTC, ETH, SOL and XRP. [Transfer evidence and outcomes](ledger_polarity_transfer_results.json.gz)

| UTC dates | Signals / clocks | Jointly priced | Weakest wins / net | All-long wins / net | Strongest wins / net | Weakest net at 1.5× costs |
|---|---:|---:|---:|---:|---:|---:|
| Nov 22–26 | 264 / 360 | 29 | 6 / −$51.12265 | 7 / −$25.13508 | 6 / −$23.34475 | −$62.62822 |
| Nov 27–Dec 1 | 272 / 360 | 23 | 2 / −$23.61231 | 4 / −$23.20390 | 2 / −$15.28091 | −$32.81926 |

In block one, 180 candidate signals had inactive preceding minutes, 38 lacked entry volume, and 17 had an unpriceable exit. In block two these were 185, 51 and 12. The candidate individually priced 24 baskets in block two, but the strongest-inversion control priced just 23 of those. For the pooled comparison on identical 52 baskets, the weakest inversion won **8/52 (15.4%), −$74.73496**, versus **11/52 (21.2%), −$48.33898** all long. A complete reference-mark diagnostic also remained negative for the weakest rule on all 264 and 272 directional labels (−$218.33 and −$227.61). Each chronological cash simulation suspended at an unknown exit before its first fully priced close. Both terminal P&Ls are unknown.

A second implementation rebuilt ranks, the original matched workbook outcomes and signed reserve vetoes. The market check enumerated all 720 clocks, independently checked 1,608 directional mark comparisons and reconstructed 984 protective leg paths across overlapping controls. All raw one-minute archive chunk hashes, the original five-minute market hash and the registered product-terms hash passed. [Ledger replay](ledger_polarity.py) · [Market replay](ledger_polarity_transfer.py) · [Market verifier](ledger_polarity_transfer_checks.py)
