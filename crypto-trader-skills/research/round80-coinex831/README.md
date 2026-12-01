# FMZ #831 CoinEx statistical arbitrage

The historical trade export date limits overlap the recorded ETH/BCH market only in May 2023. The official export gave the same error for the target and an active-market control. The result leaves archive availability unresolved.

Stage the pinned listing as `source831.md` and the archive front-end files with their exact filenames and hashes from the report. Run `python collect_831_coinex_archive.py` in the prescribed scratch layout, `python verify_831_archive_frontend.py <scratch>`, and `node verify_831_lifecycle.cjs <scratch>`. The last command runs the original code under controlled synthetic account responses to verify its order timestamp and partial-fill bookkeeping. [Evidence and exact inputs](../fmz-native-round80-831-coinex-archive-overlap.json)
