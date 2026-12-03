# FOMC statement continuation at 14:06 New York

**The first five minutes moved together much more often on statement days, but following that move lost money in every year.** On the twelve production-market baskets with fully observable modeled exits, two finished positive after costs (16.7%). The twelve gross outcomes already summed to −$7.34. Fees of $5.73 and estimated execution drag of $2.92 reduced the total to **−$15.99**. At 1.5 times the modeled fees and drag the total was −$20.31.

The calendar contains all 23 regular FOMC statement releases from 2024 through November 2026. The original statement pages give 14:00 Eastern for each. Of the 23 release windows, 18 met the predeclared BTC/ETH agreement and 17.8-basis-point threshold, compared with 4 of the 23 prior-week windows. The direction and threshold came from completed spot bars with a one-minute gap before simulated entry. Each eligible four-of-five basket used three contracts per selected asset. Release times, Binance candles and venue-specific prices are independently traceable. [Federal Reserve calendar](https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm) · [Official Binance archive](https://github.com/binance/binance-public-data) · [Frozen rules](fomc_post_protocol.md)

| Release year | Statements | Signals | Priced on production | Net wins | Gross USD | Fees + drag USD | Net USD | Stressed net USD | Account drawdown USD |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 2024 | 8 | 7 | 2 | 0 | −2.09 | 1.15 | −3.24 | −3.82 | 3.24 |
| 2025 | 8 | 6 | 5 | 1 | −2.39 | 4.09 | −6.48 | −8.53 | 9.02 |
| Jan–Nov 2026 | 7 | 5 | 5 | 1 | −2.85 | 3.41 | −6.26 | −7.97 | 7.80 |

Chronological release accounts settled the same production baskets as the standalone simulation in each independently funded year. Of six signals without a settled production basket, two had too few eligible coins, two lacked entry evidence and two failed the budget. Same-clock always-long won 4/12 and returned −$8.22. The reverse won 8/12 with gross +$8.39, net −$0.26 and stressed net −$4.59. Its higher win rate still left a loss after expenses.

On production placebos, June 11, 2025 yielded +$0.06 versus −$1.63 on the corresponding June 18 release. June 10, 2026 yielded −$1.93 versus −$5.23 on the June 17 release. Those were the only meeting pairs with both returns measurable. Of the two 2024 placebo signals, one failed the budget and the other lacked a verified exit, leaving that chronological account's terminal value unknown. Two priced pairs provide little information about a calendar effect.

No testnet release or placebo basket produced a verifiable round-trip result. The 2024 and 2025 signals lacked four eligible products. Among the five 2026 release signals one failed budget, two lacked entry evidence and two had unknown standalone exits. The 2026 chronological release account suspended on an unresolved position. Historical one-minute prices model portfolio outcomes and give no proof of fills, queue priority, release latency or current liquidity.

## Reproduce

Run from this directory. The second command additionally validates the retained original public-response cache. The portable files allow the same audit without the optional raw flag.

```text
python -B fomc_post_delta.py
python -B fomc_post_checks.py --raw
```

The audit cross-checked the original meeting calendar, 23 statement pages, 92 checksum-verified Binance archives, and reconstructed portfolio calculations from source candles. The market pack records 660 Delta query receipts. The SHA-256 of the result is `424ad10a751a3990d16dacfcad68e71d4f975dae18cbc2f49a495b779a57360c`. [Signal pack](fomc_post_signals.json.gz) · [Delta market pack](fomc_post_market.json.gz) · [Portfolio results](fomc_post_results.json.gz) · [Independent checks](fomc_post_checks.py)
