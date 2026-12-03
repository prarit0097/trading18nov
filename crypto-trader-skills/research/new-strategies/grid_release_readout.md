# Do multi-level grid fills predict the next ten minutes?

The original workbook grid reached several distinct prices in one half-hour on eight occasions. The affected price levels were 27.6–131.6 basis points apart. Buying after a downward sweep or selling after an upward sweep lost after costs in both registered date ranges. None of the eight four-coin baskets passed the account model.

The source was the default long-only ladder from catalogue strategy 4785. A buy cluster meant its model bought at two or more distinct levels. A sell cluster meant the model took profit at multiple levels. Two fills at the same price counted once. This tests the direction after the ladder was crossed. A grid fill reconstructed by a historical broker is a model event. [Original grid source](https://www.fmz.com/strategy/428789) · [Frozen experiment](grid_release_protocol.md)

| Public production endpoint diagnostic | September 8–15, 2025 | November 8–15, 2025 |
|---|---:|---:|
| Signals / eligible half-hours | 4 / 383 | 4 / 383 |
| Long / short signals | 3 / 1 | 2 / 2 |
| Individually priceable coin legs | 16 / 16 | 16 / 16 |
| Individual legs profitable after base costs | 4 / 16 | 3 / 16 |
| Absolute movement large enough to clear stress in the best direction | 4 / 16 | 8 / 16 |
| Directional gross | +$0.54 | −$8.51 |
| Fees | $5.69 | $4.24 |
| Execution allowance | $2.89 | $2.16 |
| After both costs | −$8.05 | −$14.91 |
| After 1.5× costs | −$12.34 | −$18.11 |
| Opposite-direction net at the same clocks | −$9.13 | +$2.11 |

Each signal was repriced on BTC, ETH, SOL and XRP at three contracts per coin. The directional comparison uses exact ten-minute candle openings with reported volume of at least three contracts. The 32 prices represent eight common market events. Summed leg outcomes are diagnostics; they do not represent funded portfolio returns. No testnet leg had price evidence at both endpoints.

**Account feasibility.** September's four production-market signals each failed because SOL exceeded the individual margin budget even at 5×. November's four passed individual eligibility but required $178.64–$187.43 combined at 5×, against $109.44 available under the 80% research margin allowance. Both matched controls also had zero admitted baskets. Testnet had no usable planning prices for any of the eight. No orders were submitted; realized P&L and account win rate are unavailable.

**Timing and verification.** Each anchor had 720 consecutive half-hour source bars in each block, including the seven-day warm-up. All eight signals survived an independent run of the original broker stopped at the source candle close, before the scheduled entry one minute later. A separate verifier recomputed the distinct-price thresholds, signed events, margin reasons and all endpoint costs. These 2025 dates are separate from the original strategy-selection and ten-minute census dates; other studies had access to the 2025 archive. The historical model uses product specifications available in the research archive. Contemporary historical contract-change records and actual intrabar fill priority were unavailable. [Market receipts, original modeled levels and outcomes](grid_release_results.json.gz) · [Broker replay](grid_release.py) · [Independent checks](grid_release_checks.py)
