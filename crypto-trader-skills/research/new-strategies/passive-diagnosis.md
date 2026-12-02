# What happened after the simulated passive fills?

Across the three hypothetical accounts, 782 settled trades generated **−$0.13 gross** and **−$180.20 after costs**. Modeled commissions of $143.55 and exit execution drag of $36.52 explain almost the entire pooled loss. Of 361 gross winners, only 173 finished positive. Initial price movement commonly went against the passive order. A sustained directional disadvantage beyond the fill minute did not replicate consistently across periods.

The study uses the previously registered one-minute Delta India testnet public candle windows of April 16–30, May 16–30 and June 16–30, 2026 UTC. It covers modeled penetrations, three contracts per order and the original stops, targets and ten-minute deadline. Multiple rules can participate in the same event. An additional 24 inferred fills had unresolved exits. [Verified extension report](passive_extension.json) · [Public tape and reproduction method](passive_extension.py)

## Which outcomes explain the loss?

| Cohort | Trades | Gross USD | Commission USD | Exit drag USD | Net USD |
| --- | ---: | ---: | ---: | ---: | ---: |
| Peer dip bid | 119 | +31.82 | 19.46 | 4.95 | +7.41 |
| Wick supply offer | 230 | −82.25 | 43.79 | 11.15 | −137.19 |
| Volume node recoil | 433 | +50.31 | 80.30 | 20.42 | −50.42 |
| BTC | 424 | +9.92 | 109.46 | 27.85 | −127.39 |
| ETH | 310 | −6.05 | 22.13 | 5.63 | −33.80 |
| SOL | 38 | −4.02 | 11.91 | 3.03 | −18.97 |
| XRP | 10 | +0.02 | 0.05 | 0.01 | −0.04 |

Rule and symbol rows are two views of the same fills. BTC alone incurred $137.31 of modeled drag and commissions. The peer dip bid's three-period total hides losses in April and June. The wick offer lost money before costs. The volume-node rule generated positive gross cash P&L, which its turnover consumed.

| Exit | Count | Mean modeled minutes | Gross USD | Net USD |
| --- | ---: | ---: | ---: | ---: |
| Ten-minute deadline | 633 | 10.00 | −6.65 | −145.55 |
| Stop | 102 | 1.89 | −182.06 | −209.08 |
| Gap stop | 1 | 1.00 | −0.77 | −0.86 |
| Target | 22 | 2.73 | +87.17 | +80.67 |
| Gap target | 24 | 1.04 | +102.18 | +94.61 |

The average hold was 8.45 minutes, with a median of ten. Exit times use the fill-minute start and the simulator's minute-boundary convention. The 103 one-minute exits concentrate much of the sequence uncertainty. Deadline exits produced little gross directional value relative to their costs.

## Last-trade prices around the fill

For a buy use side +1, for a sale −1. Signed change is `10,000 × side × (observed trade close / limit − 1)`. The immediately preceding positive-volume minute's close measures the distance between the last observed trade and the limit. Positive pre-placement values indicate a better hypothetical entry. At subsequent boundaries, a positive value means the traded close moved in the position's favor relative to its limit. At +1 minute the measured close belongs to the modeled fill minute. At +5 and +10 it belongs to the candles starting four and nine minutes later. The actual fill timestamp, queue position, bid, ask and midpoint are unavailable. These are trade-price observations, including after a modeled stop or target. They are separate from realized P&L.

| Observation | Visible / 782 | Median signed bp | Matched 737 median bp | Positive in the matched 737 |
| --- | ---: | ---: | ---: | ---: |
| Last pre-placement close versus limit | 764 | +5.873 | +5.868 | 664 |
| +1 minute close versus limit | 782 | −1.136 | −0.965 | 283 |
| +5 minutes | 765 | −0.294 | −0.294 | 361 |
| +10 minutes | 759 | +0.279 | +0.279 | 376 |

The typical fill gave up the apparent pre-placement advantage in its first minute. A trade is selected precisely because the price traded through the resting quote, which mechanically favors adverse first-minute paths. At ten minutes the median was close to flat, well below the approximate 14.8 bp turnover hurdle when prices are stable. The result does not identify who initiated the market trades or why.

For a separate comparison, measure each event's signed return **from its +1 close to its +10 close**, excluding the penetration minute. Match it to the same instrument, side and UTC clock minute on both adjacent calendar dates within the same study block. Require positive-volume prints for both horizons on all three dates. Compare the event drift to the average of its two neighboring drifts. Among 579 matched strategy observations the median paired difference was +0.537 bp. By April, May and June it was −2.395, +1.189 and +2.321 bp. Collapsing repeated symbol/side/minute events gives 552 matched events with a +0.267 bp median difference and 280 positive differences. Same-clock matching controls for timing and direction while leaving volatility, depth, public information and market regime unmatched. The direction reversal by month and near-zero median do not establish persistent adverse selection or a profitable rebound.

## Price extremes and missing evidence

Three observed ten-minute markouts exceeded 100% in absolute value. On 24 May at 18:16 UTC the ETHUSD testnet candle opened at $2,098.05 and closed at $1. A modeled $11 peer-dip bid stopped at $10.85. The ten-minute observation closed at $2,090, implying **+1,890,000 bp** relative to the hypothetical limit long after its simulated exit. The all-fills ten-minute arithmetic mean was +2,625.9 bp. The median was +0.279 bp. Preserving the raw archive and reporting both shows how a few testnet prints dominate an average.

All 49 modeled fills whose entry minute's high–low range exceeded 10% of their limit occurred in May. Their combined net was −$11.93. The other 733 still lost $168.27 after costs. For the volume-node rule alone those 15 wide-range fills contributed +$34.98 of its +$29.72 May net. The remaining May observations for that rule netted −$5.26. For peer dip, five wide-range observations supplied +$9.07 of +$23.15. This is a retrospective sensitivity description using the entire fill minute. Its range was unavailable at quote placement.

The 24 unresolved positions had observable positive-volume closes for 24, 18 and 13 events at +1, +5 and +10 minutes respectively. Their median markouts were −4.675, +8.137 and +4.403 bp. These partial paths cannot settle the positions. Full trade paths, queues and fees would be needed to distinguish ordinary price noise from a genuinely exploitable or adverse execution mechanism. No exchange fill or strategy promotion follows from this diagnosis. [Reproducible calculations](passive_diagnosis.py)
