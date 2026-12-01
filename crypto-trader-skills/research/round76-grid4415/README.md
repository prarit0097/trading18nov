# FMZ #4415 integer timestamp compatibility

The published source uses a decimal timestamp string. Strict offline validation rejects it before orders enter the model. The comparison adds only the integer conversion before serialization. The modeled broker now uses the integer sent by the strategy. The 50 ms historical result preserves the earlier independently reconciled fill sequence. [Original strategy](https://www.fmz.com/strategy/322284) · [Comparison](fmz-native-round76-4415-source-timestamp.json)

Copy the two JSON reports and original pinned source `4415.md` into a scratch directory. Recreate the input and receipts following [Round 62 qualification notes](../fmz4415-round62/qualification-notes.md). Run `python verify_grid_compat4415.py --folder <scratch> --round62 <round62-scripts> --artifacts <round62-inputs>`. The verifier replays the unchanged failure and the compatible 50, 100 and 200 ms cases without writing reports.
