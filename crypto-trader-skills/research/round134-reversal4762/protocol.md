# FMZ #4762 fixed calendar alternatives

Keep the first one-second July 1, 2026 poll and the zero, 25, 100 and 250 ms added delays from the earlier weekly check. Include both other staged BTC inverse calendar roles `next_week` and `quarter`, mapped to July 10 and September 25. Recheck `this_week` as a control. Preserve the nominal 1 BTC available collateral, one-contract order, default 10× leverage, 0.1 USD slippage and 0.2 percent take profit.

If the quote archive has no valid state at the first cut, apply the source's 100 ms invalid-ticker polling interval until a causal quote arrives or one minute elapses. Do not move the start based on size, price, or outcome. Separate an on-grid entry bound, possible displayed fill, profit-price arithmetic and actual admission. Retain the contract if any required field is missing. Record no scored result unless a complete fixed scope is supported independently of venue-price rounding guesses and unobserved order results.
