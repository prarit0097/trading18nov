# #4425 Binance dual-wallet historical replay

The published FMZ strategy opens equal BTC perpetual positions in two one-way wallets. This historical model preserves the original decision and execution helpers. Public venue records corroborate the short limit target and depth for the remaining long's market exit. The modeled wallet state, order latency and matching assumptions appear in the reports. No account operations ran.

In the preserved Round 83 scratch folder, two detached runs have frozen receipts named closed4425.json and closed4425-repeat.json. Recheck those receipts, raw depth, signed prints, costs and funding with Python 3.13.

```powershell
py -3.13 verify_execution4425.py
```

To reconstruct both receipts, run `stage_execution4425.py` in the scratch folder, then use the project's [offline launcher](../round69-bybit1101/sandbox.ps1). Set `Root` to this scratch folder and `Script` to `lifecycle4425.cjs`. Run once with `Argument` set to `closed4425.json` and again with `closed4425-repeat.json`. Run the verifier afterward.

The source program and Node executable are local scratch copies. The prior Round 73 folder holds the pinned quote, normalized L25, derivative ticker and official mark archives. New scratch files include the independent Binance signed-trade and funding ZIPs and raw BTCUSDT exchange frames for minute offsets 0 and 976. Report hashes cover all evidence.
