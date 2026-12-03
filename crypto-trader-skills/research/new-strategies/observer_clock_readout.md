# The research host's clock lagged two independent time services

At the December 3 measurement the Google and Microsoft time services both indicated that UTC was ahead of the local host by about **224 milliseconds**. The intersection of their delay- and dispersion-adjusted feasible intervals was **+198.19 to +248.68 ms**. A positive difference makes a freshly published exchange event appear newer than its local receive timestamp. This is large enough to be a plausible explanation for the 41–89 ms discrepancy seen in an earlier recording. The measurement took place hours later and cannot determine the offset in that earlier recording. [Prior native observations](book_transport_report.md) · [Exact packets and timings](observer_clock_results.json)

| Source | Replies | Estimated offsets (ms, server minus local) | Interval common to that source's replies |
|---|---:|---|---|
| Google | 3/3 | +223.88, +224.75, +224.51 | +188.64 to +260.41 ms |
| Microsoft | 3/3 | +225.80, +223.83, +223.44 | +198.19 to +248.68 ms |
| Cloudflare | 0/3 | UDP queries timed out | Unknown |

Windows reported that its time service was stopped when queried. These observations leave the cause of the local offset open. The measurement used ordinary unauthenticated NTP and assumed honest servers with correctly measured timestamps. Different network delays in the two directions widen the interval. We calculated the interval from the actual sends, receives and each server's advertised root delay and dispersion. [NTPv4 clock equations](https://www.rfc-editor.org/rfc/rfc5905#section-8) · [Frozen methodology](observer_clock_protocol.md) · [Independent packet arithmetic](observer_clock_checks.py)

The old study's eligibility decisions and the active account pilot retain their original clock rules. Before drawing new conclusions about the exchange feed, measure host time around the same capture and evaluate local arrival order separately from the exchange timestamps. A difference between clocks cannot repair stale prices or demonstrate filled orders.
