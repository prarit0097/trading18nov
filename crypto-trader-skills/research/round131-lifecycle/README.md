# FMZ #4629 native ETH IOC capacity

The publisher's October 16, 2021 archive preserves the same 584 executable lines as the pinned source. Native Binance USD-M depth updates and book tickers independently cover the first modeled ETH IOC short and closing BUY at 00:02:45 and 00:33:20 UTC on November 1. At zero, 25, 100 and 250 ms added delay, both collection and transaction clocks show a matching price and displayed size above the 0.004 ETH request on both legs. The 100 ms depth reconstruction shows a 4,317.15 USDT ask on the transaction clock and 4,317.30 USDT on the receipt clock. The report preserves the exact observations and modeled fee reconciliation. Signed FMZ requests, the original portfolio and attributable market fills remain unverified.

Copy the verifier and collector to a scratch folder. Use Python 3.11 or newer with Beautiful Soup. Complete the earlier [Round 110 reproduction](../round110-4629/reproduce4629.md) to produce the pinned trace. The collector downloads about 11.2 MB of compressed public data across five bounded requests. The verifier validates their hashes before reconstructing the depth stream.

```powershell
curl.exe -fSsL 'https://web.archive.org/web/20211016084452id_/https://www.fmz.com/strategy/322094' -o '4629-author-20211016.html'
python -B fetch_native.py
python -B verify_native.py '<absolute Round 110 path>/round110-4629-extended-eth.json'
```

The [host archive probe receipt](4629-host-archive-probes.json) records the bounded Wayback search for a 2021 public FMZ runtime. The nearest returned Linux bundle archive is June 2023.
