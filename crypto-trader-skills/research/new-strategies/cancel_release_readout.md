# Strategy 4122 had no canceled stop to trade

Across two registered weeks, the original strategy called its cancellation function **2,613 times**. **Zero calls removed a pending order.** A trading rule based on a canceled re-entry therefore had zero eligible offers. Both the registered and relaxed cost comparisons have no P&L or win-rate denominator. No forward price outcomes were opened for this experiment.

The source submits a buy stop at the lower Bollinger band after price closes above that band, and a sell stop at the upper band after price closes below it. Under the original historical broker, every one of the 29 submitted stops in these windows was already on its triggerable side at the submitting close. The strategy also routinely requests cancellation whenever it does not see a fresh crossing. Counting those requests as abandoned orders would have generated false signals. [Original source](https://www.fmz.com/strategy/441183) · [Preregistered cost and timing rules](cancel_release_protocol.md)

| Native simulated broker observations, BTC and ETH | July 14–20, 2026 | August 14–20, 2026 |
|---|---:|---:|
| Scheduled four-coin decision clocks | 336 | 336 |
| Observable clocks | 336 | 335 |
| Cancel requests, across both anchors and entry IDs | 1,288 | 1,325 |
| Requests while a different order was still pending | 12 | 2 |
| Requests that removed the intended pending stop | 0 | 0 |
| Buy or sell stops submitted | 25 | 4 |
| Stops already on their triggerable side at submission close | 25 | 4 |
| Eligible four-coin offers before or after cost gate | 0 | 0 |

One August source candle lacked complete inputs for both anchors together. In the other 671 clocks, no abandoned stop level existed from which a fee-positive distance, direction or model order could be derived. All signal and account rules retain the original three-contract size and four-market scope. No exchange orders were sent.

The plain pinned runtime and the runtime recording cancellation transitions produced identical native closed lots, open lots, pending orders and terminal positions per segment. The independent behavioral test submitted one genuinely resting stop, tried a different ID, canceled the matching ID, then submitted a marketable stop that filled before the next cancellation. It observed one true removal, one unaffected unrelated order and one no-op after a fill. A separate fixture confirmed that a second cancellation of an already removed order is a no-op. A public historical broker cannot establish the order flow of actual market participants. Other studies previously used these calendar dates.

[Recorded native transitions](cancel_release_results.json.gz) · [Source replay](cancel_release.py) · [Independent checks](cancel_release_checks.py)
