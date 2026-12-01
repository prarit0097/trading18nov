# FMZ #5767 KuCoin first-of-month quote replay

The ten dates and settings were fixed before the exchange trade archives were inspected. Seven days contain both the first opening predicate and a later closing predicate at the 35 USD illustrative center. Six are long-spread candidates and one is a short-spread candidate. A predicate crossing can use a several-minute-old quarterly print, since the source reads the last traded price.

The unmodified source then ran with one inverse lot per leg, a 60-second poll and archived bid/ask quote receipts. Across four configurations for each of these seven days, the first leg lacked a supported immediate execution in 16 runs. In the other 12, the first buy has displayed capacity and the quarterly quote at the sell intent fails the 5-second receipt-age cap. Each of those quarterly bids is also below the modeled limit. No run reaches the paired exit. A limit can rest and fill later. That requires separate order acknowledgement, queue and repeated-order evidence, which this test does not assume.

## Reproduce

Stage the pinned strategy Markdown as `5767.md` and the prior vendor coverage snapshot as `tardis-coverage-2026.json` in a prior-data folder. Copy the preregistration to a new scratch directory. Use the explicit folders in each command. The scripts retrieve only public market archives and use an offline order adapter.

    python screen5767.py --data <scratch> --prior <prior-data>
    python fetch_candidate_quotes5767.py <scratch>
    python replay5767.py --data <scratch> --prior <prior-data> --output <scratch>/quote-replay.json

The report embeds the verified source, market and byte-level evidence. The dates and source settings describe an offline scenario, with the original 2020 operator deployment still unresolved. [FMZ original](https://www.fmz.com/strategy/207009) · [KuCoin public archives](https://historical-data.kucoin.com/index.html?prefix=data/futures/daily/trades/)

## Resting-order timing check

The follow-up runs the exact source with a modeled acknowledged resting quarterly order. The September 1 case becomes flat when the historical trade-through events are assigned to its limits. A separate scan verifies that earlier quote crossings could change the first closing poll from 12:01 to 06:14 UTC. The available archive therefore supports two distinct execution paths under different fill assumptions. Keep the outcome pending.

Copy `screen5767.py` and `replay5767.py` into the scratch folder for the first command below. Download the KuCoin 2024-09-01 BTCUSDM funding ZIP and checksum from the daily `fundingRates/BTCUSDM` archive. Download the corresponding `1m`, `1h` and `12h` ZIPs and checksums under the daily `mark/BTCUSDM/<interval>` archive. Save contract responses for XBTUSDM and XBTMU24 from the public `/api/v1/contracts/<symbol>` endpoint as `contract-<symbol>.json`.

    python verify_gtc5767.py --data <scratch> --source <prior-data>/5767.md --output <scratch>/kucoin-gtc-close5767.json
    python verify_quote_trade_clock5767.py <scratch> <scratch>/kucoin-gtc-close5767.json <scratch>/kucoin-gtc-clock-boundary5767.json
