# FMZ #4756 startup template check

The published futures liquidation strategy calls three missing precision helpers before opening a market connection. Twelve startup controls run the exact source for linear and inverse BTC and ETH aliases. Adding only the preceding export as a diagnostic no-op confirms each next required dependency. Neither the complete startup nor a historical result is verified. [Startup report](round133-4756-startup-boundary.json)

The follow-up inspects the two pinned public FMZ archives from Round 109. Exports with similar names take different arguments. The report also records the quote-stream routes the original helper constructs, with the published default and alternate branch. [Publisher source](https://www.fmz.com/strategy/323894) · [Prior template inputs](../round109-4756/reproduce4756.md)

Copy the two verifiers to scratch. Reuse the pinned author Markdown and the two archives with the filenames in the Round 109 instructions.

    node startup.cjs PINNED_4756_MARKDOWN startup-proof.json
    python -B audit_startup.py ARCHIVE_DIRECTORY ROUND109_TEMPLATE_REPORT_JSON
