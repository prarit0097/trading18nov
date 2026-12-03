# Prior Treasury auction demand lost on all four priced production signals

**Keep this rule out of the Delta demo strategy.** Across 42 New York cash opens in July and November 2026, stronger or weaker demand at the preceding U.S. Treasury note auctions produced four directional signals. All four lost on Delta India production prices when modeled with fresh starting cash at each signal. The two signals that could be modeled on testnet also lost. These are historical simulations of BTCUSD, ETHUSD, SOLUSD and XRPUSD baskets with three contracts per coin.

## Costed results

Amounts are USD. The first table resets the $136.80 virtual account at each signal to compare the candidate, always-long and reversed directions on identical priced clocks. Stress increases the base fee of 5.9 bp and the additional execution allowance of 3 bp per side by 50%.

| Period and venue | Signals | Priced | Wins | Gross | Fees | Added execution cost | Net | Stress net | Matched long net | Matched reverse net |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| July, testnet | 1 | 1 | 0 | +0.0570 | 0.5626 | 0.2861 | −0.7917 | −1.2161 | −0.7917 | −0.9057 |
| July, production | 1 | 1 | 0 | −0.1587 | 0.5627 | 0.2861 | −1.0075 | −1.4319 | −1.0075 | −0.6901 |
| November, testnet | 3 | 1 | 0 | −4.1895 | 0.6401 | 0.3255 | −5.1551 | −5.6380 | +3.5925 | +3.5925 |
| November, production | 3 | 3 | 0 | −9.0759 | 1.7962 | 0.9133 | −11.7855 | −13.1402 | +1.5771 | +6.1957 |

The **chronological November production account** lost $5.1189 on Nov 10, failed the normal planning check on Nov 11, then lost $3.2203 on Nov 24. It closed two baskets, with **−$8.3392 net**, −$9.2150 at stressed costs and $8.3392 maximum closed-equity drawdown. The other three simulated accounts matched their standalone results in the table, with drawdowns of $0.7917, $1.0075 and $5.1551 respectively. Testnet's prior-minute activity check rejected Nov 11 and Nov 24. There were no unresolved exits after an admitted entry. No actual account orders were submitted.

## Scheduled opportunities and Treasury evidence

The signal used an increase in **both** bid-to-cover and indirect bidders' share of competitive awards versus the previous auction of the same original tenor to go long. Two declines meant short. Mixed results or conflicting auctions mapping to the same NYSE open meant no trade. The demand measure uses accepted primary dealer, direct and indirect competitive awards. Broader investor motives and dealers' hedge positions are unobserved. [Frozen rule](treasury_demand_protocol.md)

| Month | NYSE opens | No qualifying auction mapped to open | Mixed or conflicting | Signals and directions |
|---|---:|---:|---:|---|
| July | 22 | 18 | 3 | July 9 long |
| November | 20 | 15 | 2 | Nov 10 short, Nov 11 short, Nov 24 long |

July 9 used the July 8 auction of a reopened 10-year note. On July 27 the two-year and five-year auctions pointed in opposite directions. Their July 28 opening clock appears once and abstains. The Thanksgiving holiday moved the Nov 25 auction's review to Nov 27, when the NYSE opened at its usual time and closed early. Its evidence was mixed. All July decisions used **13:30 UTC**, all November decisions **14:30 UTC**, including Veterans Day, an NYSE session. [NYSE hours and holiday calendar](https://www.nyse.com/trade/hours-calendars)

The modern TreasuryDirect search returned 45 eligible nominal note auctions from March through November, five per month, including reopenings. All 45 dated results PDFs, separately published XMLs and the current TreasuryDirect index agreed on the CUSIP, bid-to-cover and the three competitive award amounts. The original PDFs were matched by printed release date plus CUSIP. July's archived XMLs give issuer-stated release times. In total 37 of 45 original XMLs report a release minute, between 11:32 and 13:02 Eastern. The eight newer-format XMLs, including November's five, give competitive close times and omit the release minute. November's PDF creation metadata falls on each auction day, but file creation and closing times cannot prove publication or arrival at a historical host. The public source files were retrieved retrospectively. Using only source results with an explicit historical release minute leaves July's one losing signal. [July 8 original results PDF](https://www.treasurydirect.gov/instit/annceresult/press/preanre/2026/R_20260708_2.pdf) · [TreasuryDirect releases](https://www.treasurydirect.gov/auctions/announcements-data-results/announcement-results-press-releases/auction-results/) · [November 25 original XML](https://www.treasurydirect.gov/xml/R_20261125_3.xml)

The 64 public Delta responses, product specifications and compact one-minute paths are in the [market evidence](treasury_demand_delta.json.gz). The [dated PDF extracts and source hashes](treasury_demand_auctions.json.gz), [original XML fields](treasury_demand_xml.json.gz) and [every scheduled clock, control and settlement](treasury_demand_results.json.gz) are portable. Run `python treasury_demand.py` for the offline replay. These dates have previously appeared in unrelated strategies and the sample is too small to infer that reversing the rule would be profitable.

The [independent check](treasury_demand_checks.py) verified all 45 original releases against their PDFs and two independently queried public indexes. The older Fiscal Data table contained 37 eligible records and stopped in October. The current TreasuryDirect index included all 45. The check also reconstructed the 42 opens, four signals, matched controls, marks, fees, risk decisions and closed-equity drawdowns on both venues.
