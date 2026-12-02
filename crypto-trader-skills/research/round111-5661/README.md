# August 1 ETHUSDTM order-book check

The earliest sell permitted by the smallest threshold that admits a later long requests one contract at 3,166. The best received bid at the modeled 08:00:00.248240 UTC arrival shows 840 contracts at 3,166.90. The separate minimum-threshold sell requests one at 3,181 at its modeled 08:35:00.463740 UTC arrival. Its bid shows 119 at 3,181.72. Each earlier limit crosses the visible bid.

All ten alternate openings at 09:10 request one at 3,187 against a visible ask at 3,187.24. By 09:15, 536 contracts traded strictly below the limit with a sell aggressor, including 48 at 3,186.99 at 09:11:05.708 UTC. These are shared market prints across alternative observations. All thirteen later hypothetical held-long exit orders cross the visible bid. Earlier sell requests, later buy requests and exits provide conditional comparisons. Actual order submission, position, queue and fills remain unverified. [Tardis quote and trade schemas](https://docs.tardis.dev/downloadable-csv-files/data-types)

The 2023 issuer notice establishes a 0.01 price tick, and the current public contract schema reports one contract per lot. The archived prices confirm the cent grid. The positive one-contract comparisons pass those rules. Earlier KuMEX SDK code forwards the original negative short-exit quantity even though it documents a positive quantity requirement. The actual SDK version, valve, poll timing and venue checks remain open. [KuCoin tick adjustment](https://www.kucoin.com/announcement/en-announcement-of-the-adjustment-tick-size-for-eth-usdt-margined-perpetual-contract-on-july-15-2023) · [KuCoin contract schema](https://www.kucoin.com/docs-new/rest/futures-trading/market-data/get-all-symbols)

## Reproduction

Use Python 3.11 or later and run from the directory containing this verifier. Point the three input arguments after the current directory to the August Round 110 cohort scratch, the published Round 106 verifier and the pinned Python strategy Markdown. The Round 110 directory can be regenerated with its own reproduction instructions.

```powershell
curl.exe --fail --silent --show-error --location --output 2024-08-01-quotes.csv.gz https://datasets.tardis.dev/v1/kucoin-futures/quotes/2024/08/01/ETHUSDTM.csv.gz
python -B verify-5661-aug-quotes.py . C:/scratch/eth5661-late ../round106-5661/verify_march_5661.py C:/scratch/5661.md
```

Compressed quote SHA-256 `6ffacd6a0bdf3c635ff7d48426bf7a7bfa9b4e1c871f64b68d41cfb56fdf57d7`. The verifier checks original strategy and trade tape hashes and processes 3,611,331 quote events. It uses only public market data and an offline recorder.

