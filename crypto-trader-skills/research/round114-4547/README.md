# FMZ #4547 June 1 AXS and SUSHI replay

Round 115 supersedes the SUSHI direction and P&L in the original Round 114 JSON. The Round 114 selector used an empty-position input to set the new symbol side. With the original held AXS short passed into the selector, the 01:30 rotation selects a SUSHI short. The subsequent 01:45 open-position check can take a different branch. See the [Round 115 correction](../round115-4547/README.md) for the verified state trace and remaining market evidence. The earlier JSON and its verifier remain available to reproduce the forced-long scenario recorded by the Round 114 audit. No qualified strategy score was added.

The AXS sensitivity run varies scan delay, route delay, and the fee. Use the same Round 75, Round 112 and Round 113 evidence layout recorded in the [Round 113 replay instructions](../round113-4547/README.md). The Round 113 verifier must be at `round113/ghost-next/verify_ghost4547_reversal.py` under the research data root. The repository checkout provides the original strategy verifier.

Run these commands from the folder containing the Round 114 scripts and capture manifests.

```text
python -B audit_ghost4547_sweep.py --repo <repository checkout> --research-root <research data root>
python -B collect_ghost4547_sushi.py quotes
python -B collect_ghost4547_sushi.py entry-depth
python -B verify_ghost4547_sushi.py --repo <repository checkout> --research-root <research data root> --issuer <SUSHI archive evidence folder>
```

Skip the collector commands when the captured files are already present. The verifier checks the pinned manifests and raw file hashes. The issuer folder contains `issuer-sushi-receipts.json`, two dated exchange-information bodies and the mark, funding and trades archives and checksum sidecars with `-file.body` and `-checksum.body` suffixes.
