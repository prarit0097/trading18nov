# FMZ #217 reproduction

Copy this directory into scratch. The parent of that directory should contain a sibling directory named 642. The release reports record the pinned source, publisher archives, data URLs and SHA-256 values. Retrieve the exact pinned export as 217.md and the dated publisher archive pages as YYYYMMDDhhmmss.html next to stage.py. Place the BTC weekly snapshot and trade files in the 642 directory as BTC-USD-190802-books.gz and BTC-USD-190802-trades.gz. Place quarterly snapshots and trades next to stage.py as quarter-books.gz and quarter-trades.gz.

Run stage.py from the scratch copy. This recovers the unchanged C++ hedge module and checks it against the historical publisher HTML. Copy hedge.inc into fills and copy [the intent checkpoint](../fmz-native-round65-217-okex-cpp-calendar.json) next to stage.py without changing its bytes. Install the nlohmann/json single-header distribution as json.hpp next to stage.py. From fills, run stage_fills.py and compile replay_fills.cpp as C++17 with floating-point contraction disabled.

Run the compiled replay in a network-disabled environment from fills. Each invocation accepts one-way private latency in milliseconds followed by the output path.

~~~text
replay.exe 1 native-1.json
replay.exe 25 native-25.json
replay.exe 25 native-repeat-25.json
replay.exe 100 native-100.json
replay.exe 250 native-250.json
python report_fills.py
~~~

The verifier checks the repeat receipt, the raw snapshots supporting all four primary fills, and inverse P&L and fees using decimal arithmetic. The scored cohort uses the 25 ms replay.
