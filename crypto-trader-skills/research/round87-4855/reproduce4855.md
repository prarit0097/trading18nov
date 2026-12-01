# FMZ Turtle Soup pinned-host diagnostic

The archived August 2019 mirror and the public FMZ strategy contain the same executable. The unchanged strategy expects four external functions. Its original author package name and sizing maps refer only to OKEX BSV/USD. The public strategy description mentions other instruments and periods. Its copy and editor URLs return no public template bindings or instrument presets.

Run `python verify4855.py` from this folder to check the three mirrored sources, public loader fields, the two matching offline receipts and the pending-only report.

For an offline replay, retain the R78 BTC/ETH 240-minute quote and trade prefixes in their original scratch directory. Keep the official public `backtest_javascript_wasm.js` under the name `official-backtest.js` and stage the Node binary in this folder. Rebuild the six causal poll inputs and execute with the same [offline launcher](../round69-bybit1101/sandbox.ps1) used for other third-party source.

```powershell
python market4855.py
$sandbox=Read-Host 'Full path to the offline launcher'
$root=(Get-Location).Path
& $sandbox -Root $root -Script 'host4855.cjs' -Argument 'host-receipt.json' -TimeoutSeconds 60
& $sandbox -Root $root -Script 'host4855.cjs' -Argument 'host-repeat.json' -TimeoutSeconds 60
python verify4855.py
```

The diagnostic preserves exact published strategy logic up to the unavailable trading helper. Each simulated account has fixed positive collateral. The BTC and ETH diagnostics use matching venue keys and reject the resulting `NaN` sizing inputs before sending any order. The result applies to the six sampled 3-second poll clocks on August 1, 2019, and the pinned local numeric runtime. The author-linked helper, exact BTC/ETH settings, and actual trade closes remain unavailable.
