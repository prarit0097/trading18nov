# Pooled cross-coin lag response

**Keep this rule out of demo trading.** It won **7 of 101** fully priced standalone four-coin baskets (6.93%) over 20 historical sample dates. Its combined gross was **−$20.17** before estimated trading costs and its net was **−$104.42**. The exact four-coin exits of 55 other standalone attempts remain unknown. The two sequential account simulations each suspended on an unresolved exit, so neither has a known final account return. [Frozen rule](lag_response_protocol.md) · [Market outcomes](lag_response_results.json)

Every eligible clock used 60 completed Binance perpetual-market minutes per coin ending one minute before decision. The previous ten cross-coin return transitions estimated whether relative outperformance had recently continued or reversed. The last five-minute block supplied the cross-section and a dispersion check. The rule went long the top two forecasts and short the bottom two, holding three Delta demo contracts in each. It modeled the existing 1% stop, 2% target, ten-minute deadline, account limits and cost assumptions. No trade was submitted. [Implementation](lag_response.py) · [Public input extract](lag_response_inputs.json.gz)

| Standalone four-coin basket, USD | November 11–20 | November 22–December 1 |
|---|---:|---:|
| Scheduled decisions / signals | 720 / 390 | 720 / 386 |
| Inactive prior minute / insufficient entry volume | 208 / 76 | 288 / 46 |
| Planner or entry-reserve veto | 2 | 0 |
| Fully priced / unresolved exits | 64 / 40 | 37 / 15 |
| Net winners / fully priced | 4/64 (6.25%) | 3/37 (8.11%) |
| Gross P&L | −9.6669 | −10.4991 |
| Fees / execution drag | 36.3198 / 18.4677 | 19.5337 / 9.9324 |
| Net P&L / net at 1.5× costs | −64.4544 / −91.8482 | −39.9651 / −54.6981 |
| Sequential account known outcomes | 0/1 wins, −1.3824 | 0 settled |

The 101 priced standalone baskets reached each of the 20 dates. Only one UTC date had positive summed net among its priced baskets (+$0.09). The worst date lost $14.83 among priced baskets. These are reset-cash observations, with $136.80 and zero prior daily losses at each decision. In the sequential version available cash and daily losses carry forward, and one unobservable exit freezes the simulated account. The first account's only known close lost $1.38. [Per-basket records](lag_response_results.json)

| Same clocks priced under both directions | First block | Second block |
|---|---|---|
| Candidate versus always long | 4/63 vs 20/63 wins. −$62.16 vs −$51.34 | 3/37 vs 8/37 wins. −$39.97 vs −$33.86 |
| Candidate versus opposite directions | 4/63 vs 9/63 wins. −$62.16 vs −$48.42 | 2/35 vs 5/35 wins. −$38.42 vs −$48.52 |
| Ten-minute mark endpoints on every signal | 26/390 candidate vs 80/390 always long | 14/386 candidate vs 51/386 always long |

The candidate underperformed always long on after-cost win count and matched traded-price net in both periods. Its loss started before fees in both. Lower fees alone could not turn the known sample profitable. The market dates were used in other campaign studies. Minute-volume filters are retrospective observability checks: aggregate volume cannot prove three contracts were available at the candle open. There is no authenticated account performance estimate here.

The independent verifier reconstructs forecasting from pairwise return differences instead of the original center-and-fit computation. It checks all 1,440 decisions and 776 signals, recomputes the matched mark endpoints, and reconciles 1,723 modeled leg records including controls and repeated account/standalone observations. Run `python -B lag_response_check.py` against the portable extract. The capture builder verifies the original source chunk digests before reducing the data. [Independent verifier](lag_response_check.py) · [Source manifest](crosslead_v2_manifest.json)
