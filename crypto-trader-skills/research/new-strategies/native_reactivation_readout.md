# Did the move continue when all four coins started trading again?

Across the three ten-day periods the original repricing direction won after costs in **15 of 108** settled, independently funded production-market simulations (13.9%). It lost **$95.43**. For all 124 signals, the four-coin production mark moved in the predicted direction before costs 57 times (46.0%). Only 14 mark moves paid the modeled round trip (11.3%). Neither later period provided a positive base-case production result.

### What counted as reactivation

A native testnet trade candle had to report zero contracts in at least two coins, including SOL or XRP. In the next minute all four had to print at least three contracts. Previously silent coins had to reprice in the same direction relative to their pre-gap marks, and the basket's move had to exceed modeled trading costs. A full additional minute separated that observation from entry. The sample tests a trade-feed transition. It cannot establish that Delta suspended trading or reopened an auction. The distance between a testnet trade and its prior mark can include a persistent venue basis.

| 2026 UTC periods | Scheduled | Missing activity records | Broad lull | All four resumed | Below-cost or sign veto | Funding veto | Offers | Distinct offer dates | Long / short |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| July 11–20, initial | 14,386 | 190 | 4,016 | 134 | 117 | 4 | 13 | 6 | 10 / 3 |
| Aug 11–20, later | 14,386 | 83 | 4,196 | 160 | 98 | 8 | 54 | 8 | 53 / 1 |
| Nov 22–Dec 1, later | 14,386 | 118 | 5,293 | 406 | 343 | 6 | 57 | 10 | 29 / 28 |

### Protected ten-minute outcomes

Each independent offer starts with $136.80. Win counts use fully settled baskets. The full archive separates prior inactivity, opening size, margin vetoes, unresolved exits and subsequent chronological suspension.

| Venue and period | Known settlements / offers | Wins | Gross USD | Commission | Execution drag | Net USD | Stress net USD | Chronological settlements and outcome |
|---|---:|---:|---:|---:|---:|---:|---:|---|
| Demo July | 2/13 | 1 | −0.60 | 1.13 | 0.57 | −2.31 | −3.16 | 2, −$2.31, drawdown $3.64 |
| Demo August | 2/54 | 0 | −0.07 | 1.16 | 0.59 | −1.82 | −2.69 | 0 before unresolved exit |
| Demo November | 3/57 | 1 | +4.27 | 1.57 | 0.80 | +1.90 | +0.72 | 0 before unresolved exit |
| Production July | 12/13 | 1 | −0.85 | 6.81 | 3.47 | −11.13 | −16.27 | 0 before unresolved exit |
| Production August | 42/54 | 3 | +1.53 | 23.83 | 12.12 | −34.42 | −52.40 | 17, −$17.56, drawdown $17.56 |
| Production November | 54/57 | 11 | −6.80 | 28.56 | 14.52 | −49.87 | −71.41 | 3, −$4.77 before unresolved exit |

At matched production settlements in July the candidate was $1.00 behind always-long and $1.71 behind reverse. It equaled always-long in August and exceeded reverse by $3.05, while still losing $34.42. In November it was $9.10 behind always-long and $9.47 behind reverse. The sole positive demo case had three settled baskets on 57 offers and seven separate unresolved standalone exits. In the four chronological accounts with an unresolved exit, terminal profit and drawdown remain unknown.

### A price benchmark on every offer

| Venue and period | Correct gross direction / marks | Net-winning marks | Candidate mark net | Always-long net | Reversed net |
|---|---:|---:|---:|---:|---:|
| Demo July | 4/13 | 1 | −$12.13 | −$10.81 | −$10.14 |
| Demo August | 26/54 | 3 | −$53.73 | −$53.69 | −$41.77 |
| Demo November | 28/57 | 8 | −$57.32 | −$41.67 | −$33.80 |
| Production July | 4/13 | 1 | −$12.30 | −$10.98 | −$9.98 |
| Production August | 25/54 | 3 | −$52.93 | −$52.88 | −$41.21 |
| Production November | 28/57 | 10 | −$52.78 | −$46.12 | −$38.14 |

Mark outcomes compare the entry and ten-minute mark opens, including modeled round-trip commission and drag. The signed mark benchmark underperformed both controls in each period. Only seven of 124 demo offers had a complete standalone trade path. Production has denser observations but remains a public candle model. Minute prints, aggregate volume and frozen product terms cannot prove displayed liquidity, queue priority or a fill. The three periods have been used in other research, some signals overlap and the outcomes do not establish a live win probability. No orders were placed.

Verified 43,158 scheduled clocks across 240 original native demo and 928 original production responses. The checker independently rebuilt source coverage, signal sides, funding vetoes, protected legs, risk decisions and matched comparisons. Run `python -B native_reactivation.py` and `python -B native_reactivation_checks.py` for portable replay. Add `--raw` to the checker to compare against the original URL-specific market response bytes in scratch. Signal archive SHA-256 is `4fc5a5460b0751bd0ab8d80a2677b39fc6e51db7c76fe79441d1095b49bd4db8`. Results SHA-256 is `ff83ec9ab48f811e76e2a81136a81a280e752315e8d33121a998b65baf567428`.
