# Production comparison for all flagged demo market-minutes

The exit-horizon sensitivity identified 80 distinct market/minute observations with a demo trade open more than 5% from the demo mark. The complete set, 79 SOL and one XRP, was fixed before downloading the matching production bars. Forty original public HTTP pages supply both trade and mark OHLC for the exact same minutes on each venue. Their response SHA-256 digests reproduce every number.

New demo receipts matched all 80 original archive values. Demo's trade-to-mark deviation was **559.53 to 9,997.34 basis points**. Every matched production deviation was **within 8.37 basis points**, despite positive reported trade volume on both venues. This extends the earlier two-example finding to the full set flagged by that historical sensitivity criterion. It says nothing about unselected minutes, venue matching logic behind the recorded bars, or executable prices for a particular order.

For qualification, retain original fills only when verified from the demo account's order and settlement receipts. Historical public research should keep the original bar result, the contemporaneous production comparison and mark sensitivity available so these gaps do not get mistaken for broad crypto moves.

[Matched price and raw receipt archive](demo_print_all_gaps.json.gz) · [Reproducible check](demo_print_all_gaps.py) · [Earlier targeted comparison](demo_print_crosscheck_readout.md)
