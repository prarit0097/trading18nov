# CoinEx BCH-quoted markets and FMZ #831

The May 4, 2023 CoinEx notice fixes an 08:00 UTC cutoff on May 9 for ETH/BCH, CET/BCH, LTC/BCH and XRP/BCH. CoinEx scheduled cancellation of remaining orders and return of reserved assets. The strategy waits two minutes after placing each order before reading its order status. An order sent close to the cutoff therefore requires the venue cancel or fill state, including any fill before cancellation.

Kaiko's dated reference catalog provides six direct CoinEx BCH-quoted records. Their overlapping range envelopes end in November 2021. The May 2023 window covers the four later-dated instruments. CoinDesk returned identical authorization errors for the pre-May warmup and the controls. The strategy remains pending.

## Reproduction

Run the scripts from this directory using Python with Requests and Beautiful Soup installed.

1. Stage the pinned FMZ Markdown as `source831.md` and the saved original FMZ publication as `fmz-publisher831.body`. Their required hashes are in the verification script and report.
2. Run `python probe_archive831.py` and `python probe_providers831.py` to capture official notices, instrument metadata, controls and candle access responses. To reproduce the sealed round offline, retain the captured bodies and the two probe receipt JSON files together.
3. Run `python verify_831_cutoff.py` to check the captured bodies against their receipts, verify the source and delisting cutoff and regenerate the report. Live page bodies can vary between captures.
