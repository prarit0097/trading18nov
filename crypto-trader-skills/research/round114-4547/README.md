# FMZ #4547 June 1 AXS and SUSHI replay

These offline checks use the original 51-contract selector and the original FMZ order callbacks. The AXS sensitivity run varies scan delay, route delay, and the fee. The SUSHI replay continues the original AXS close callback into the SUSHI entry, tests the same-asset decision, and covers the SUSHI exit at the next rotation.

Use the same Round75, Round112, and Round113 evidence layout recorded in the Round113 replay README. The Round113 verifier must be at `round113/ghost-next/verify_ghost4547_reversal.py` under the research data root. The repository checkout provides the original strategy verifier.

Run from the folder containing the Round114 scripts and capture manifests:

```text
python -B audit_ghost4547_sweep.py --repo <repository checkout> --research-root <research data root>
python -B collect_ghost4547_sushi.py quotes
python -B collect_ghost4547_sushi.py entry-depth
python -B verify_ghost4547_sushi.py --repo <repository checkout> --research-root <research data root> --issuer <SUSHI archive evidence folder>
```

Skip the collector commands when the captured files are already present. They use only first-day public access and reuse files already present. The verifier validates the pinned capture manifests and raw file hashes. The issuer folder contains `issuer-sushi-receipts.json`, two dated exchange information bodies, and the `mark`, `funding` and `trades` ZIPs and checksum sidecars stored with the `-file.body` and `-checksum.body` suffixes.

The modeled SUSHI leg uses a 15-second scan delay, 40 ms for routing plus no extra acknowledgement delay and a 4 bp fee. It checks marketability against contemporaneous displayed size on both clocks, original depth-dependent sizing, dated issuer filters, and independent signed price, mark and funding archives. The model stops after the strategy closes SUSHI and selects AXS. BTC/ETH qualification, actual order admission and fills, historical account results and the subsequent AXS order remain unverified.
