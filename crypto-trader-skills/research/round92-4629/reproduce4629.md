# FMZ #4629 equity stop and basket order verification

Use Python 3.11 or later. The verifier uses standard libraries, the original pinned source and the public 24-market excerpt archived in Round 74. It needs no credentials.

Obtain the original source from the pinned raw GitHub URL in the report and save it as source4629.md. Use the Round 74 public collector to obtain the 2021-11-01 UTC excerpt and its checksum manifest if these files are missing locally.

    python collect_index4629.py --folder <quote-folder>
    python verify4629.py --source source4629.md --quotes <quote-folder>

The second command runs offline. It verifies the archive hashes, executes exactly hashed decision functions with inert fixtures, and regenerates fmz-native-round92-4629-equity-and-order-gates.json. All order handoffs stop in an in-memory recorder. The seeded account and two market quantity filters are explicit diagnostics. The market books use the historical relay receipt clock.

At 700 USDT margin equity against a fixture threshold of 800, the stop loop preserves tested long, short and flat states. The same short sample then reaches 108 ETH sell attempts through the original quote-based sizing and request formatting. It shows 67 blocked BTC sell decisions at the stated 0.001 lot fixture. The historical books constrain passive displayed liquidity but include no actual admitted strategy orders or settlement receipts.
