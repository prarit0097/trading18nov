# Does six months of order-flow learning identify a profitable direction?

The cost-aware model admitted **zero of 1,464 held-out hourly opportunities**. Its best forecast after trading costs and the downside penalty remained below −15 basis points in each test month. With no admitted trade, the deployed rule's win rate is unobserved. Its simulated cash balance stayed flat. A separately registered clock that deliberately bypassed the cost gate let us check what happened when the model had to choose a direction.

The model learned from five Binance USD-M futures markets, BTC, ETH, SOL, XRP and DOGE. It used the buyer-initiated share of quote turnover, flow persistence, recent price response and cross-coin agreement. Each side's learned distribution supplied a net expected return, net win probability and expected excess loss beyond 50 basis points. Sparse states were shrunk toward the same coin's training history. Both fits found 160 observed coin-and-state combinations. The formula and thresholds were frozen before scoring. [Binance's official archive definitions](https://github.com/binance/binance-public-data)

### Which dates did the model see?

| Fit | Training dates | Hourly clocks | Asset labels | Following evaluation |
|---|---:|---:|---:|---|
| January 1–April 30, 2026 | 120 | 2,880 | 14,400 | May 1–June 30 chronological validation |
| January 1–June 30, 2026 | 181 | 4,344 | 21,720 | September and October, evaluated separately |

July and August supplied no training or validation labels. The final fit remained the same throughout the two test months. The latest feature closed five minutes before entry. Forecasts used only earlier fitted groups; future ten-minute prices were used to grade those forecasts. Five labels from the same clock share market risk. The 21,720 asset labels are not independent market days.

### Direction even when the cost gate declined

External labels are equal-weight ten-minute Binance futures markouts using traded opens, with 5.9 bp commission and 3 bp execution allowance per side. A gross directional win means the signed basket ended in the predicted direction. Predicted and observed asset win rates use individual asset-level price labels; the net-win count uses the five-asset basket.

| Phase | Clocks | Gross directional wins | Net-winning baskets | Mean candidate net, bp | Always-long net, bp | Reverse net, bp | Predicted / observed asset win rate |
|---|---:|---:|---:|---:|---:|---:|---:|
| May–June validation | 1,464 | 714 | 172 | −18.39 | −18.68 | −17.21 | 17.62% / 13.07% |
| September test | 720 | 360 | 113 | −17.80 | −17.50 | −17.80 | 16.61% / 16.81% |
| October test | 744 | 371 | 84 | −18.23 | −17.54 | −17.37 | 16.57% / 11.64% |

Across the two final months the preferred direction was gross-correct at 731 of 1,464 clocks (49.9%). After costs 197 of 1,464 baskets won (13.5%). The predicted probability of a profitable individual coin was close in September and too optimistic in October. A price-direction forecast near 50% could not pay the measured cost budget.

### One fixed Delta check per test day

The 12:35 UTC diagnostic bypassed only the positive model-score requirement. Each venue ranked all five coins on earlier two-hour turnover and sought four that met the existing margin and risk rules at three contracts each. The table reports independent offers and fully settled modeled baskets.

| Month and venue | Settled / offered | Net wins | Gross USD | Commission | Execution drag | Net USD | Stress net USD |
|---|---:|---:|---:|---:|---:|---:|---:|
| September demo | 3/30 | 0 | −1.62 | 1.24 | 0.63 | −3.50 | −4.44 |
| October demo | 0/31 | — | — | — | — | — | — |
| September production | 25/30 | 4 | +3.50 | 10.33 | 5.25 | −12.09 | −19.88 |
| October production | 17/31 | 4 | +3.45 | 7.14 | 3.63 | −7.33 | −12.72 |

DOGE was selected in every one of the 42 settled production diagnostic baskets. Their aggregate gross modeled gain was $6.95; after commission and drag, 8 of 42 won and the loss was $19.41. On the same 25 September settlements always-long lost $16.38 and reverse lost $19.02. On the same 17 October settlements these controls lost $14.87 and $14.23. Beating those controls on the restricted noon sample still produced a loss in both months. The chronological September production simulation ended at −$12.09 with $12.62 maximum drawdown. October production resolved 14 baskets before suspension; their known net was −$5.52. The remaining account outcome and both demo account terminal returns are unknown because entered baskets lacked verified exits. The admitted strategy and diagnostic are distinct populations.

### Reproducibility and decision

The frozen model did not qualify for demo execution. Forecasts used Binance USD-M proxy labels and equal asset weights; Delta evaluation used its own prices, active-volume tests, 1%/2% brackets, ten-minute hold and four affordable instruments. Product metadata are the archived snapshot. Neither the external labels nor the minute-bar simulations are verified fills.

All 40 official Binance ZIPs and 1,350 original Delta candle responses were checked against saved hashes. Independent replay reconstructed the source features, exact training/test separation, conditional forecasts, all 2,928 validation/test decisions, four-of-five/fixed portfolio controls and chronology. From this directory, run `python -B flow_learning.py`, `python -B flow_learning_checks.py`, `python -B flow_learning_delta.py` and `python -B flow_learning_delta_checks.py`. Add `--raw` to both checkers to audit the original files in scratch. Score archive SHA-256 is `66c2f3fe19da3eaf91acc3990d2aa0ba08eb30e25c79e0aa9d16470a2662831d`; Delta results SHA-256 is `62d8621f6703b7360c209b4611f35616ef4c55a287a799da70df3bce8584c52e`.
