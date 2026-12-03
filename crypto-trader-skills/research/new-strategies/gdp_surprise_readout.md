# US GDP surprises and ten-minute crypto returns

The frozen rule declined all eight later GDP releases. Even the largest surprise forecast a 22.75-basis-point crypto move, below the 26.7-basis-point stressed cost hurdle. Ignoring that hurdle generated a combined modeled production loss of $4.558710 across six baskets, including one profitable year and one losing year. The evidence supports keeping the rule out of the demo strategy.

## What was knowable at the release

Use the latest previously dated Atlanta Fed GDPNow forecast and the BEA's **first** reported annualized real growth rate. Every eligible forecast was dated at least one calendar day before its release. GDPNow provides a public model forecast. The difference measures surprise relative to that model. Changes in GDP itself or deviations from market consensus answer other questions. Both inputs use the one-decimal headline precision before taking the difference. Attributing an order to one minute after the public embargo assumes timely access to the headline. No historical client receipt or market-depth record establishes it. [Atlanta Fed source and vintage methodology](https://www.atlantafed.org/research-and-data/data/gdpnow) · [BEA original release archive](https://www.bea.gov/news/archive)

| First release date | Prior GDPNow | First BEA | Surprise, percentage points | Frozen forecast, basis points |
|---|---:|---:|---:|---:|
| Jan 30, 2025 | 2.3% | 2.3% | 0.0 | 0.00 |
| Apr 30, 2025 | −2.7% | −0.3% | +2.4 | −22.75 |
| Jul 30, 2025 | 2.9% | 3.0% | +0.1 | −0.95 |
| Dec 23, 2025 | 3.5% | 4.3% | +0.8 | −7.58 |
| Feb 20, 2026 | 3.0% | 1.4% | −1.6 | +15.17 |
| Apr 30, 2026 | 1.2% | 2.0% | +0.8 | −7.58 |
| Jul 30, 2026 | 1.5% | 1.5% | 0.0 | 0.00 |
| Oct 29, 2026 | 3.3% | 3.4% | +0.1 | −0.95 |

The slope was −0.00094797563639 ten-minute BTC/ETH fractional return per percentage point of surprise, trained on 24 quarterly releases dated 2019–2024. The training and later samples share no release. Eight later quarters were scored without refitting. The later dates are historical and can coincide with other studies. The Fed workbook's TrackRecord sheet listed September 30, 2026 as the release date for the quarter ending that day. The original BEA embargo gives October 29. The model uses that embargo and the separately archived October 28 forecast. [BEA October 29 release](https://www.bea.gov/news/2026/gdp-advance-estimate-3rd-quarter-2026)

## Direction-only diagnostic

The benchmark is the equally weighted open-to-open BTC and ETH Binance spot return between one and eleven minutes after the embargo. Across six nonzero later forecasts four gross directions were correct. Only two exceeded base costs. The protected native model separately chose four of BTC, ETH, SOL, XRP and DOGE for three contracts each, including cash, margin, ten-minute holding period, costs and native stop/target evidence. [Frozen rules](gdp_surprise_protocol.md)

| Four-coin production replay in USD | 2025 | Jan–Nov 2026 |
|---|---:|---:|
| Reported releases / nonzero forecasts / modeled settlements | 4 / 3 / 3 | 4 / 3 / 3 |
| Wins after costs | 2 | 0 |
| Gross P&L | +4.407600 | −4.491900 |
| Fees / execution drag | 1.573033 / 0.799847 | 1.393148 / 0.708381 |
| Net / stressed net | +2.034719 / +0.848279 | −6.593429 / −7.644193 |
| Same-clock always-long / reversed net | −6.442382 / −6.442382 | −7.941029 / +3.252738 |
| Sequential max drawdown | 1.120770 | 6.593429 |

All six native production diagnostic outcomes settled in this model. No testnet basket settled. Five offers lacked enough eligible coins and one lacked entry evidence. The production comparison is too small and inconsistent to establish a winning probability. Lowering the gate after seeing the dates would require a fresh test.

From this directory run `python -B gdp_surprise_delta.py` and `python -B gdp_surprise_checks.py`. With the original sources present on F, add `--raw` to the verifier. It checked 32 BEA releases, the final earlier-dated GDPNow for each quarter, 64 native Binance spot responses, 180 Delta pages, budgets, same-clock controls and the running cash accounts. The result SHA-256 is `bf82cba7ac37a19054555f07c703811bf5287f8f3c5ae3a2defacdccd50bc088`. [Verification](gdp_surprise_checks.py) · [Portable source evidence](gdp_surprise_vintages.json.gz)
