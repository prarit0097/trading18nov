# Did prior activity predict a complete four-coin test window?

Across 2,880 fixed Delta India demo clocks, 397 had four usable entry prints, four deadline prints ten minutes later and ten intervening one-minute marks for every coin. Among windows with a known predictor and known outcome, a positive result followed an active prior minute in **204/734 (27.8%)** and an inactive prior minute in **193/2,135 (9.0%)**. Restricting collection to positive precursors would discard **193 of 397** usable windows (48.6%). The flag can help prioritize recording or inspection while preserving the full scheduled collection. It measures historical data coverage.

| 2026 UTC block | Complete / scheduled | Complete after active prior, known outcomes | Complete after inactive prior, known outcomes | Days with higher / lower / equal active-prior rate |
|---|---:|---:|---:|---:|
| July 11–20 | 60 / 720 | 28 / 153 | 32 / 560 | 4 / 4 / 2 |
| August 11–20 | 52 / 720 | 22 / 135 | 30 / 583 | 5 / 4 / 1 |
| November 11–20 | 182 / 720 | 109 / 297 | 73 / 422 | 10 / 0 / 0 |
| November 22–December 1 | 103 / 720 | 45 / 149 | 58 / 570 | 10 / 0 / 0 |

The precursor uses only the minute starting two minutes before each entry, leaving a full minute before the scheduled trade. Every BTCUSD, ETHUSD, SOLUSD and XRPUSD print minute must contain at least three contracts. A known failure on any coin vetoes that four-coin observation. An absent row with no known veto stays unknown. Ten clocks had unknown prior status, four had unknown future status, and three had both; the union is eleven distinct clocks. All 2,880 clocks remain in the scheduled denominator. All four date blocks are prior campaign data. The finding repeated more consistently in the two November periods than in July and August.

Of 791 observable four-coin entry minutes, 394 lacked a qualifying four-coin deadline; all 397 successful pairs had the required mark path. A descriptive check found SOL was the sole deadline blocker on 198 of the 394 failures, XRP alone on 127, ETH alone on six, and BTC alone on none. The remaining 63 had multiple blockers. Volume at a minute does not establish resting depth for three contracts at its opening price. This test excludes intermediate trade-volume requirements, account margin, prediction direction, and bracket execution. A triggered protective exit could still be unpriceable. Missing archive coverage is retained explicitly. No returns were calculated.

The [preregistration](coverage_lag_protocol.md) preceded scoring; its original CRLF/BOM file SHA-256 was `3cacbc3feb86b4a75e5644e0f432cba86fdbdde2c5fb8388718081a7e92ebf0`. The checker verifies the normalized registration hash, every source digest of the [published coverage inventory](tape_calendar_coverage.json) and its four original exact endpoint counts. Run `python -B coverage_lag_check.py` to reproduce all cohorts offline. [Observed counts](coverage_lag_results.json) · [Checker](coverage_lag_check.py)
