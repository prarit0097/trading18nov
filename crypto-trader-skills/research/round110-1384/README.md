# DAR listing market and source checks

The checksummed Binance trade and aggregate-trade files agree across 87,137 opening prints and 65,006 aggregate rows. The 579-DAR seller group appeared 36.286 seconds after the modeled sell request. Another 1,646 DAR sold at a different price in the same millisecond. The archive cannot establish parent order size or account attribution.

An in-memory broker shows that the original strategy can return flat under the default setting when two buys yield precisely 579 DAR and its single sell fills. This supplies a source behavior control. November 4 opening book data require provider authorization and original settings, accepted orders and P&L remain unknown. [Strategy publication](https://www.fmz.com/strategy/324178) · [Binance data archive](https://data.binance.vision)

Use the [Round 81 instructions](../round81-listing1384/README.md) to stage the pinned source and raw trade archives under a scratch directory's round81/listing1384 folder. Copy the Round 81 reference JSON from research into that folder. Put the Round 110 verifier and two Tardis JSON receipts under the same scratch directory's round110/listing1384 folder. Download the DARUSDT November 4 aggregate trade ZIP and checksum into that folder and run verify_listing1384.py from Round 81 if needed to verify the prior input. Then run verify_listing1384_quantity.py in Round 110.
