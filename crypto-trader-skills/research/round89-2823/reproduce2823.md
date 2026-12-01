# FMZ #2823 publisher and historical clock verification

Run these commands from the evidence scratch directory. The lineage script reads the two public PineCoders pages. The funding script uses Pillow to extract the ticker and position plots from the pinned screenshot. The signals script checks alternative timing maps against existing BTC and ETH daily archives. The last command verifies and regenerates the pending report.

```powershell
python lineage2823.py
python funding2823.py
python signals2823.py
python verify2823.py
```

Use the first-party links and checksums in the report for the nine monthly funding ZIPs and nine monthly one-minute mark-price ZIPs. Prefix `mark-` to the downloaded mark-price filenames and associated local checksum files. Keep the R85 `public` archive directory with the market ZIPs referenced by `signals2823.py`, including the October 2023 BTCUSDT one-hour ZIP for the price check.

The publisher chart reveals five sustained position spans, with the final long still open. A short position visibly shrank around June 15. Funding bounds assume the charted quantities and consider the first-short reduction scenarios documented in the report. The bounds include the previously unexplained account component. Individual funding postings and exact execution remain unverified.

PineCoders' public helper used the default lookahead mode and was later deprecated. The catalogue explicitly passes `lookahead_on` inside its wrapper. The 4D timing models and causal fixed-daily input are identified separately in the signal receipt. Their entry intents are not exchange fills or profit results.
