# Prospective residual study at 02:58:58 UTC on December 3

**Six of 141 scheduled decision clocks had finished. None produced a signal.** All 24 expected phases for those clocks were recorded. The public observer collected no orders or fills and had no model exposure to reconcile. Win rate, drawdown from settled trades and net P&L are undefined. Another 135 decision clocks were scheduled after the cutoff. [Verified counts](residual_forward_review_results.json) · [Registration](residual_forward_registration.json)

| Decision UTC | Verified result |
|---|---|
| 01:05, 01:20, 01:35 | XRP failed the frozen positive-volume history requirement at all three. |
| 02:05, 02:20 | XRP had an incomplete trade or mark history at each clock. |
| 02:35 | All four preceding trade histories had 13 active candles. The notional-weighted dislocation forecast was 0.531 basis points against a 26.7 basis-point requirement. |

The review pins the registered worker, original strategy and dependency hashes. It rebuilds each signal using only the eight timestamped public history responses available during its observation window and checks decision, entry and exit ordering. A future signal receives two distinct estimates. The delayed closed-candle replay uses the original brackets, modeled stop gaps, exact ten-minute candle deadline, combined margin, daily loss control and costs. It records an unresolved exit when trade data are insufficient. Its candle opening price may predate completion of the decision request. A separate public quote comparison requires the registered fresh bid, ask, displayed depth and mark, applies direction-specific entry and exit sides, and estimates 5.9 basis points of commission and 3 basis points of additional execution cost per side. Its endpoint request starts 600 seconds after the entry batch completed. The actual delay and leg receipt times are retained. The endpoint alone cannot verify intraperiod stop fills or an exact executable quote at the deadline.

The portable snapshot contains decoded public data, source URLs, timestamps and the original HTTP body digests as recorded by the collector. The original wire bodies cannot be reconstructed from normalized bar values. The archive contains no account responses. [Sealed inputs](residual_forward_review_inputs.json.gz) · [Auditor](residual_forward_review.py)

From this directory run `python -B residual_forward_review.py` to rebuild the saved report and `python -B residual_forward_review_checks.py` to run the chronology, gap, directional cost and exposure fixtures. To review a newer snapshot, use `--asof` with an elapsed timezone-qualified timestamp, plus distinct `--snapshot` and `--out` destinations to retain this checkpoint.
