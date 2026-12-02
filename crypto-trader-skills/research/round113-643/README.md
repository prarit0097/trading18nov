# July BTC and ETH calendar spread gate

The six exact July 1, 2020 markets supply 2,493,208 native quote events. Each candidate computes the source's price offsets from a 30-hour moving average and screens the six directions at three-second UTC polls. Across six overlapping combinations of candidate warmup and forming-hour handling, 146,003 polls pass the separate five-second freshness check. The largest fresh spread is 0.2958% and none reaches the source's strict 2% entry gate.

The pre-day FMZ lanes that matched all twenty-four earlier high/low comparisons match only 19 to 23 July closing prices within a tick. July closes come directly from the dated native trade archive in this run. The prior rolling warmup remains conditional and separate from the venue's exact July history. No fills or scores are inferred.

Use the [Round 110 collection instructions](../round110-643/README.md) to recreate the dated trade files and FMZ lane receipts. Place protocol.md and the two Round 113 scripts in scratch. Run python -B stage-643-july-quotes.py with that scratch directory. Run python -B verify-643-july-full-day.py with --scratch, --prior-inputs, --source and --prior-report. The prior report is round110-643-july-warmup-boundary.json. NumPy is required. [OKX futures archive](https://docs.tardis.dev/historical-data-details/okex-futures)
