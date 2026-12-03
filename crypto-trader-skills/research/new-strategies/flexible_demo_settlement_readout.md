# Read-only settlement of a flexible Delta demo cohort

The [settlement verifier](flexible_demo_settlement.py) consumes already authenticated, stable evidence for an independently bound cohort. It matches the exact four-product roster, IOC intent, limits and mark-triggered protection with terminal exchange orders and their fills. It matches each commission to its wallet posting and reuses established trade accounting for funding and quote-currency cash flow. Partial recovery stays separate from a complete three-contract round trip. A full basket requires four completed legs. The report separately records whether first-to-last fill time stayed within ten minutes.

The [offline fixtures](flexible_demo_settlement_checks.py) exercise DOGE's 100-unit multiplier, a complete three-contract leg, partial recovery, a foreign exit, beyond-cap fill, mismatched commission/funding and uncleared inventory. All tests passed. No credentials and no order transport are part of this verifier.

No public signal has qualified for this flexible study's private order lifecycle. The present fixture covers receipt accounting and not the future route of a real order, restart ownership or the live partial-fill action. The original fixed-roster workflow remains separately pinned.
