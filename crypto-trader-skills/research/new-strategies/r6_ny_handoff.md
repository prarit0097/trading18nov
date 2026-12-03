# December 3 New York public observer handoff

At the post-pause check on December 3, 2026, both original London and New York directories contained only their pre-existing schedules. London had elapsed. The new launcher selected only the pinned, still-future New York schedule and acquired the original observer's shared process lock. It calls the original public signal producer without changing the original seven source hashes. London has zero observed source receipts and zero replacement measurements from this restart. [Source launcher](r6_ny_observer.py) · [Original manifest](positioning_session_newyork.json)

| UTC | India time | Event |
|---|---|---|
| 14:24:15 | 19:54:15 | Separate native market recorder scheduled to open |
| 14:24:35 | 19:54:35 | First original Binance prefetch scheduled |
| 14:25:00 | 19:55:00 | First of 18 original R6 clocks; eligible by funding time |
| 14:26:00 | 19:56:00 | First decision expires; any entry transmission must precede this instant |
| 15:45:00 | 21:15:00 | Last funding-eligible decision |
| 15:50:00 | 21:20:00 | Last scheduled observation; fails funding-time gate |
| 16:01:15 | 21:31:15 | Nominal end of new public companion |

Fourteen of eighteen clocks are time eligible. During the original minute, the attended operator can use the [public receipt checker](positioning_session_handoff_check.py) with that exact slot. A genuine eligible result is reported as `public_signal_verified`. Earlier readiness, a missing source, a later diagnosis, or a streaming quote cannot enroll a pilot. The private operator still needs to verify the testnet account, original price caps, four-coin coverage, remaining time, margin, daily risk, available quota and existing cohort. Neither new process calls private routes or sends orders. [Original one-cohort execution terms](round6-execution-study.md) · [Existing attended handoff](positioning_session_handoff.md)

The native run has its own [prospective registration](r6_ny_native_registration.json) and [protocol](r6_ny_native_protocol.md). It records public testnet book, mark and trade messages for BTCUSD, ETHUSD, SOLUSD and XRPUSD, at most 124 MiB uncompressed. The companion witnesses the decision receipt within its original minute and assesses sealed market history only. It starts once. It reports absent or interrupted coverage and retains missing clocks when stopped. The active launcher and eventual recorder identities are tracked in the local operation inventory. The three independent fixtures for session selection, expiry and stop/single-use behavior passed; the initial replay showed all 18 decisions pending. [Collector](r6_ny_native.py) · [Coverage replay](r6_ny_native_audit.py) · [Offline checks](r6_ny_native_checks.py)

**Owner stop before the session.** At 13:54 UTC on December 3 both New York waiting processes were stopped and their termination was verified. The native supervisor recorded its terminal stop before starting its market connection; no native child was launched. The original New York folder still contained only its registered schedule. This checkpoint therefore has zero observed New York decisions and no account orders from either observer. The 18 clocks and their 20 calibration targets have no observations from this stopped companion.
