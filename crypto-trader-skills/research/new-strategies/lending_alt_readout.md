# A smaller four-coin basket made the Aave hypothesis measurable

Keeping the five preselected event minutes and replacing BTC with DOGE made all five baskets priceable in the production candle model. Shorting ETH, SOL, XRP and DOGE won twice. It returned +$0.0357 gross and **−$3.4867 after $2.3351 commission and $1.1873 modeled execution cost**. Raising both costs to 1.5 times produced −$5.2479. Simply buying the same roster lost $12.7722. There were no account orders. [Frozen comparison](lending_alt_protocol.md) · [Portfolio results](lending_alt_results.json.gz)

| Venue and month | Standalone short wins / closed | Gross USD | Net USD | Sequential drawdown USD |
|---|---|---:|---:|---:|
| Demo September | — / 0 | — | — | 0.00 |
| Demo October | — / 0 | — | — | Unknown |
| Production September | 0 / 1 | +0.6252 | −0.0783 | 0.0783 |
| Production October | 2 / 4 | −0.5895 | −3.4084 | 5.6266 |

Testnet vetoed three offers for inadequate entry-minute volume and one for inactive prior trading. The fifth offer was admitted in October, but the exit could not be priced. The sequential testnet account suspended subsequent admissions. Its final October P&L and win rate are unknown. In the original BTC-inclusive experiment no basket settled, so there is no matched realized-return difference between rosters. Five production observations from four UTC dates cannot establish a future win probability. The small roster improved execution coverage while the cost-adjusted direction test still failed. [Original four-product study](event_lending_model_readout.md)

The independent checker read the original public minute-response bytes, recomputed all available per-leg protective exits, fees, execution allowances, aggregate P&L, chronological suspension and drawdown for both signed accounts. Ten DOGE trade/mark responses per venue supplement the original 80 four-product responses. Portable runs use `python -B lending_alt.py` and `python -B lending_alt_checks.py`; `--raw` on the checker verifies the original local HTTP response cache. [DOGE candles](lending_alt_doge.json.gz) · [Checker](lending_alt_checks.py)
