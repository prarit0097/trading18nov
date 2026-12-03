# Dollar reference signal on four crypto contracts

Only one of 135 scheduled decisions passed the fixed 17.8 bp hurdle. At 15:20 UTC on December 1, 2026, USD-denominated EUR fell 22.03 bp and PAXG fell 84.47 bp over the registered interval. The short basket lost $2.2665 gross on production public candles. Estimated fees of $0.5370 and drag of $0.2730 took its modeled net result to **−$3.0765**. At 1.5× execution costs the loss reached $3.4816. Both matched controls went long and gained $1.4565 net. A prior-minute inactivity check blocked the demo entry. Its independently priced ten-minute mark endpoint was −$3.1015. No order was placed. One modeled outcome cannot estimate a future win rate.

| UTC dates in 2026 | Scheduled | Missing source inputs | No common sign | Same sign below hurdle | Primary baskets |
|---|---:|---:|---:|---:|---:|
| Nov 11–20, relevant weekdays | 72 | 0 | 33 | 39 | 0 |
| Nov 22–Dec 1, relevant weekdays | 63 | 0 | 27 | 35 | 1 |

The prespecified secondary comparison included all 75 sign-consensus clocks, including the primary signal. With independent capital per opportunity, the production baskets made **$1.4619 gross and lost $61.1769 after estimated fees and drag**, with 21 profitable baskets. The matching reversed and all-long baskets also lost money across the two blocks. This comparison shares selection dates and observations with the primary test and cannot serve as independent confirmation.

| Block | Venue | Standalone wins / settled / signals | Standalone gross | Net | Stressed net | Sequential settled | Sequential net | Sequential maximum drawdown |
|---|---|---|---:|---:|---:|---:|---:|---:|
| First | Demo | 5 / 14 / 39 | −$4.3728 | −$16.6206 | −$22.7445 | 3 | Unknown | Unknown |
| First | Production | 11 / 39 / 39 | +$2.7084 | −$31.1967 | −$48.1492 | 16 | −$16.1512 | $20.2846 |
| Second | Demo | 4 / 10 / 36 | +$5.4117 | −$2.4724 | −$6.4144 | 0 | Unknown | Unknown |
| Second | Production | 10 / 36 / 36 | −$1.2465 | −$29.9803 | −$44.3471 | 29 | −$26.1175 | $32.7338 |

The sequential production account vetoed 23 and 7 plans respectively, including the effects of evolving capital and risk budgets. Each demo sequential path suspended at its first unknown admitted exit. Candle volume and modeled fill prices cannot establish actual order-book depth. The two historical windows had been used in earlier studies, and EUR/USDT and PAXG/USDT reflect prices on Binance, including trading frictions specific to those markets. This strategy has insufficient evidence for promotion.

The replay used trade-backed Binance quotes and Coinbase USD per USDT, with the last input candle closing five minutes before each decision. Independent verification used exact rational arithmetic for each classification, 30 original checksum-verified Binance archives, 15 Coinbase candle responses and 120 original production Delta candle responses. The verifier reconstructed price paths, individual mark-triggered exits, costs, portfolio gates and drawdowns. Source schema and timestamp conventions are documented by [Binance](https://github.com/binance/binance-public-data#spot) and [Coinbase](https://docs.cdp.coinbase.com/api-reference/exchange-api/rest-api/products/get-product-candles).

Run `python dollar_anchor.py` in the research directory for a portable replay using committed snapshots. Run `python dollar_anchor.py --capture` to rebuild source selections with the project research caches. Run `python dollar_anchor_checks.py` for an independent raw-source cross-check with the raw market caches present.
