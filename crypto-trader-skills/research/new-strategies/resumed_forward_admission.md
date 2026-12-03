# Prospective account admission for the second eligible R6 window

The additional eligible schedule runs December 3, 2026 from 02:15 through 03:40 UTC (07:45–09:10 IST). It contains 18 consecutive five-minute clocks. The schedule was sealed before any of its decisions. The public observer only measures the three original signals. Private admission applies only to the original large-trader divergence rule, at a decision with all required observations and the full private risk plan. UTC hour-boundary restrictions, the 60-second enrollment lifetime and the ten-minute position deadline still apply. [Exact schedule](resumed_forward_admission_schedule.json) · [Private execution terms](round6-execution-study.md)

The account reader identifies a unique eligible window from the decision timestamp and verifies its pinned manifest and every originally registered observer, signal and calibration hash. The first eligible window retains its original hash. The intervening 00:45–02:10 UTC public study has zero account-eligible clocks. A missing manifest, changed byte, unsupported clock or overlapping register entries prevent new admission. All windows share the existing single-cohort journal and account lock; adding an observation window does not grant another cohort once the study has enrolled one. Previously recorded private exposure continues through the existing recovery operation. [Schedule reader](round6_enrollment.py) · [Account controller](ioc_live_study.py)

Four local fixtures checked public-only exclusion across all 18 clocks, receipt freshness and slot substitution, schedule tampering and ambiguity, and reuse of the original settled cohort at a later eligible clock without a second order. The 33 existing IOC, margin and recovery fixtures also passed. The fixture with four settled legs exercises a synthetic venue. Run both checks using the project's Python environment:

```powershell
python -B resumed_forward_enrollment_checks.py
python -B -m unittest ioc_pilot_checks ioc_live_checks ioc_margin_checks ioc_margin_execute_checks
```

A separate authenticated account-only preflight at 00:44:57 UTC verified the India testnet environment, no open positions or pending orders, configured leverage within the cap, and day costs below the approved limit. Four fresh, adequately sized books were unavailable and this check had no current R6 enrollment receipt. Its outcome was do_not_submit, with zero orders. The new schedule starts later and requires its own current measurements. Verified demo P&L requires exchange fills and fees.
