# What remained after a confirmed #4828 inventory reversal?

The four-coin production model lost **$24.33 in July and $7.29 in November** after ordinary costs on the independently priced baskets. The demo model had four priced baskets across both windows. Its one November winner made that block profitable, while July lost. These are historical public-candle models. November production had an unresolved entered exit, so its chronological terminal result is unknown.

| UTC period | Price reference | Eligible signals | Independent closes / wins | Gross USD | Fees USD | Execution allowance USD | Base net USD | Stressed net USD | Chronological terminal net USD |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| July 14–20 | Demo | 36 | 1 / 0 | −0.56 | 0.56 | 0.29 | −1.40 | −1.83 | −1.40 |
| July 14–20 | Production | 36 | 28 / 1 | −0.36 | 15.89 | 8.08 | −24.33 | −36.31 | −15.58 |
| Nov 25–Dec 1 | Demo | 17 | 3 / 1 | +6.37 | 1.57 | 0.80 | +4.00 | +2.82 | +4.00 |
| Nov 25–Dec 1 | Production | 17 | 16 / 5 | +5.34 | 8.37 | 4.26 | −7.29 | −13.60 | Unknown |

On the same 28 July production clocks the reverse lost $23.61 and always-long lost $28.08. On 16 November production clocks those controls lost $17.46 and $21.73. The sole July demo close favored always-long (−$0.29), while the three November demo closes favored the candidate over always-long (−$7.68). The November production chronological ledger priced 14 baskets and lost $7.70 on those settlements before one unresolved exit suspended it. Resolved chronological drawdowns were $1.40 July demo, $15.58 July production, and $1.00 November demo. An independently priced set does not represent a funded sequential portfolio.

## Source reference versus movement after confirmation

The original 15-minute Pine source submits two reversal names at the same price. We counted a reversal only when prior modeled inventory was nonflat, the next observed inventory had the opposite sign, and a named order filled on the latest eligible source bar. Across 1,008 decisions, 53 had a same-direction basket signal, with six co-directed BTC/ETH pairs in November. Two November decisions lacked evaluable source input. The original simulator recorded just one named execution per eligible anchor. An independent run used 2,686 truncated states needed by the registered clocks and verified every verdict and source reference. A second pricing calculation checked 1,008 modeled candidate/control leg occurrences across both account modes.

| Public price reference | Priced anchor endpoints | Gross after confirmation USD | Effect of original simulated price USD¹ | Market entry after stressed costs USD |
|---|---:|---:|---:|---:|
| July demo | 29 / 36 | +25.40 | −39.38 | +20.68 |
| July production | 36 / 36 | +0.17 | −2.26 | −5.57 |
| November demo | 18 / 23 | +4.22 | −0.61 | −0.61 |
| November production | 23 / 23 | +3.85 | +0.71 | −1.64 |

¹ The effect is the signed difference between the hypothetical market entry at the registered clock and the already recorded modeled source fill, at three contracts. A positive number would improve gross if the earlier source fill could be reused. The historical source price cannot be booked for a later order. These single-anchor endpoints exclude bracket execution and portfolio admission.

**July demo price sensitivity.** Six ETH anchor paths on July 19 had an entry or exit open more than 5% from the corresponding mark. They contributed +$26.41 stressed to the +$20.68 anchor total. Holding the same trade prices on the other 23 paths gives −$5.73. Valuing all 29 paths at the same-minute marks gives −$4.49. The comparison is a post-hoc diagnostic using the earlier campaign's 5% dislocation screen, with original reported outcomes preserved. Those prices do not establish executable fills. [Earlier price diagnostic](deadline_mark_sensitivity_readout.md) · [Reproducible mark sensitivity](reversal_price_mark_check.py)

The original planner emits buy limits. The short candle simulations use its outputs for reserve estimates with separate side-aware risk, so those outputs cannot establish a sell limit. The four priced demo baskets were all shorts. On production, 10/10 priced July longs and 1/3 priced November longs had all four opening prints within the original buy limits. Those subsets lost $15.08 and $2.30 under stressed costs. A compatible print only establishes a price condition under the model. The original candle outcomes remain unchanged. [Buy-limit check](reversal_price_cap_check.py)

The repeated direction and economics requirement is unmet. The July and November native sample supplies too few settled baskets, and both production windows lost after costs. No account order was placed. [Frozen evaluation](reversal_price_protocol.md) · [Source evidence](reversal_price_source.json.gz) · [Source checker](reversal_price_source_checks.py) · [Protected model](reversal_price.py) · [Results](reversal_price_results.json.gz)
