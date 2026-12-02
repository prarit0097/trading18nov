# FMZ #4547 AXS reversal replay

From a folder containing the Round113 Python scripts and continuity receipt, run:

```text
python collect_ghost4547_depth.py
python verify_ghost4547_reversal.py --repo <repository checkout> --research-root <research data root>
```

The first command recaptures the three public first-day Tardis slices next to the script. Skip it when the verified raw slices are already present. The second command runs offline and prints the SHA-256 of its regenerated report.

The repository checkout supplies `research/round75-ghost4547/verify_ghost4547.py`. Preserve these paths relative to the research data root:

- `round75/ghost4547/reproducibility/` contains the exact FMZ sources, parameters and signed AXS 15-minute bar archive.
- `round112/ghost4547/` contains the previous verifier and report, the June 1 exact rank file, the midnight, 00:30 and 01:30 native AXS minute files, and the dated Binance AXS minute mark and funding archives with checksum sidecars.
- `round112/axs4547-issuer/round112-4547-issuer-math.json` contains the two dated exchange filter snapshots used for tick, lot and minimum-notional checks.

The verifier checks input digests and keeps the original FMZ entry, reversal and exit callbacks. On June 1, 2022 it models two AXS legs and stops at the strategy's next selection of SUSHI. The initial balances, timing and fee are explicit scenario inputs. The historical quote witness supports modeled marketability. Account admission, realized account P&L and SUSHI execution remain unverified.

The independent economics verifier checks all four order quantities, Decimal fees, the two full AXS closures, the signed funding schedule and 88 sampled marks. Use verify_4547_reversal_economics.py with --report, --market-dir and --out. Add --fetch to stage the two archived issuer filter snapshots and checksummed market archives. It imports the checked Round 112 issuer-archive utilities from the adjacent research folder. The two AXS legs remain conditional.
