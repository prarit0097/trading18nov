# July 2020 OKEx inverse futures roles

July 1 contract quotes and trade archives verify the original venue roles for BTC, ETH and BSV. All nine dated symbols traded in each UTC hour and had valid contemporaneous quotes at 99 consecutive three-second polls. The latest quote may precede the poll by up to 5.371 seconds.

The one-day archive supplies 24 trade hours per leg against the strategy's 51-bar calculation. Additional hourly warmup, exact Botvstools behavior and the original settings are still required to score a replay.

Copy pull_643_july.py and verify_643_july.py to a scratch directory. Run the collector and then the verifier. The nine quote files are receipt-time prefixes. The verifier compares their complete prefixes, all nine trade tapes and the provider catalogue against the collector's nineteen SHA-256 receipts. [OKEx futures archive](https://docs.tardis.dev/historical-data-details/okex)
The separate warmup probe matches all 24 July 1 hourly highs and lows for each of the six exact BTC/ETH contracts to one or more FMZ rolling lanes within a tick. The rolling names sometimes point to a different contract role and have present-day maturities in their response details. Earlier bars from the rolling lanes still lack dated corroboration, and BSV has no matching history lane. Use probe_643_july_warmup.py and verify_643_july_warmup.py after assembling the July 1 inputs above. The two evidence reports keep the pre-day and same-day checks separate.
