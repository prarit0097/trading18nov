# July–December 2024 ETHUSDTM source check

The six predeclared sessions contained 1,263,500 archived trades and 5,623 observations from the opening second of a five-minute bar after warmup. August 1 had ten above-band observations and thirteen later below-band observations. Each of the ten upper observations required a range threshold that also admitted an earlier sell from a flat position. The other five sessions produced no above-band observation.

At 08:35:00.363740 UTC on August 1, the unchanged source sends a sell of one contract at 3,181 unless its threshold is at most 0.0027466077109868777. The first apparent long at 09:10:00.665493 UTC needs a threshold strictly above 0.0034512510785159735. With the smallest passing threshold and a modeled short position at the later observation, the unchanged source first requests a buy of −1 contract. If that call returns successfully, it also requests a buy of +1. The offline harness records function calls and their arguments. The earlier KuMEX SDK evidence shows the signed quantity is forwarded even though the SDK documents a positive size requirement. Actual application poll timing, order admission and fills remain unverified. [Published strategy](https://www.fmz.com/strategy/207155) · [KuCoin archive](https://docs.tardis.dev/historical-data-details/kucoin-futures)

Use the pinned strategy Markdown with SHA-256 `e307a45a73eb6d86b29c69c00161a9961068133405bb0dfacf40942184dc1559`. With Python 3.11 or later, run the following commands from the directory containing the Round 110 scripts and protocol. The second and third arguments of the final command identify the published Round 106 verifier and the pinned Markdown copy.

```powershell
python -B stage-eth5661-late.py .
python -B verify-eth5661-late.py . ../round106-5661/verify_march_5661.py C:/scratch/5661.md
```

| Artifact | SHA-256 |
|---|---|
| Protocol | `3a27009eaaff1047547b70689a5fd9abf97ba04259cdf69c1f8d172b1a8e347a` |
| Trade archive receipts | `86041ad0843cd7eb79fba766f6ad0a8de31d3e637f194e5e8375f2ef05cd15c3` |
| Result | `d0ccf9ec81259e9d16f52ce200875d0e965fef4ca53ef6dccbf977358acefa27` |

