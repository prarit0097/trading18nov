# FMZ #3854 native BTC spot moving-average replay

The file named native-official3854.json contains the first complete buy and cover cycle on the preselected April 1, 2019 Binance BTCUSDT minute configuration. The caller, execution template and plotting dependency match all three public publisher programs. The isolated replay uses the official FMZ local engine's SMA and number-formatting helpers. This explicitly configured minute replay establishes one tested lifecycle. The original 2017 deployment settings remain unknown.

Run the independent check in the preserved Round 85 scratch folder using Python 3.13.

```powershell
py -3.13 verify3854.py
```

To regenerate the full deterministic receipt, run `stage3854.py` with the pinned source programs, archived public publisher HTML, and market files in the scratch folder. Launch `replay3854.cjs` through the project's [offline launcher](../round69-bybit1101/sandbox.ps1) with this scratch folder as `Root`. Run it once with `Argument` set to `native-official3854.json` and once with `native-official-repeat3854.json`. Then run the verifier again.

The market manifest can be regenerated with acquire3854.py. The report records all five raw Binance stream offsets, original archive hashes, and the pinned FMZ numeric-library URL and hash. The companion records one modeled closed position, with matched depth, quote-equivalent fees, final balances and separate marked drawdown. Raw signed prints verify the underlying market timeline. No exchange order was issued.
