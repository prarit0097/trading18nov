# FMZ 345080 revision comparison

The catalogue points to the July 17, 2022 published source. Its four Binance order wrappers need lowercase `uuid(16)` and the archive supplies no definition. The previous R62 check ran three first-order attempts on each of BTC and ETH using unmodified July source. Every attempt stopped before the order request. The February 26, 2022 mirror points to the same FMZ publication and has identical argument defaults. Its native FMZ order calls run on a bounded historical scope. The two revisions have distinct document and executable checksums.

`verify5462.py` checks document attribution, example execution and costs, order evidence, funding sources, and zero scored catalogue rows. Run `python verify5462.py` from this folder. The older revision results trace simulated orders on public archive data. The original bot's order, wallet and transfer records remain unavailable.

## Offline rerun

Check the references and data paths in `inputs.json` and `scope.txt`. The original trade, quote and L5 gzip files are R62 inputs. The current research also uses derivative ticker files, the original scripts, official daily aggregate-print and minute-mark ZIPs with checksum sidecars, and dated public funding JSON. Build typed data with `python build5462.py`. Use the [offline launcher](../round69-bybit1101/sandbox.ps1) with the copied pinned source and Node runtime. The replay checks the original helper bundle pinned at `fdf1a5fa55c800fcd3d796ab3c1c98e541d82345`.

```powershell
$sandbox=Read-Host 'Full path to the linked offline launcher'
$root=(Get-Location).Path
& $sandbox -Root $root -Script 'replay5462.cjs' -Argument 'ETHUSDT rerun-eth-cache.json early cache' -TimeoutSeconds 105
& $sandbox -Root $root -Script 'replay5462.cjs' -Argument 'ETHUSDT rerun-eth-delayed.json early remote' -TimeoutSeconds 105
& $sandbox -Root $root -Script 'replay5462.cjs' -Argument 'BTCUSDT rerun-btc-delayed.json early remote' -TimeoutSeconds 105
python witness5462.py rerun-eth-cache.json rerun-eth-delayed.json rerun-btc-delayed.json
python verify5462.py
```

The pinned `early-eth-repeat.json` names the cache profile. All its other fields match `early-eth.json`. `early-btc.json` is a separate receipt from a wall-clock-limited cache-profile run and still held 0.004 BTC. Its timing depends on machine load. The delayed-profile BTC run completed the author's close with no forced exit. The public funding rate and assessment timestamp agree across the archive and the historical market API. The API leaves the 2022 assessment mark blank, so the result uses an explicitly labeled causal market mark inside the preceding official minute's range.
