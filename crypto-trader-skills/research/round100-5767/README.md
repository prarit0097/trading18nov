# FMZ #5767 KuCoin BTC calendar backtest

The pinned strategy runs on September 1, 2024 with its published illustrative 35 USD spread center, 14.999 USD offset, one inverse lot per leg, 60-second polling, and 100 ms and 25 ms sequential order-delivery settings. The book-based replay assumes acknowledged GTC limits. It matches an immediate marketable order against fresh displayed liquidity. It assigns a resting fill only after a strictly crossing quote with sufficient size, at the submitted limit.

The primary path has exactly one fully closed basket at the first flat poll, 11:02 UTC, and no pending orders. Gross P&L is 0.0000000625194 BTC, fees are 0.0000000206755 BTC and net P&L is 0.0000000418439 BTC. No funding settlement falls inside the perpetual holding window. Closed-basket drawdown is zero. A separate calculation from official minute marks gives a 0.000000123185 BTC sampled drawdown on illustrative 0.001 BTC starting collateral.

Both opening timing paths and all three registered order delays close under the documented model. The later path incurs one dated funding debit. Only the primary path enters the workbook. The timing comparisons reuse the same market day and are not additional trades. These are offline BTC results, with original account history and ETH unmeasured. [FMZ strategy](https://www.fmz.com/strategy/207009) · [KuCoin futures fees](https://www.kucoin.com/announcement/kucoin-futures-fee-structure)

## Reproduce

Use the pinned strategy source and the [Round 99 data preparation](../round99-5767/README.md). Also fetch the September 1 quarterly one-minute mark ZIP and checksum from the [KuCoin archive](https://historical-data.kucoin.com/index.html?prefix=data/futures/daily/mark/XBTMU24/1m/), and place them beside the perpetual mark and funding archives.

    python verify_quote_gtc.py --data <scratch> --source <pinned-source.md> --prior ../round99-5767 --output <scratch>/kucoin-quote-gtc5767.json
    python assemble_scored5767.py <scratch>/kucoin-quote-gtc5767.json <scratch> <scratch>/fmz-native-round103-5767-modeled-basket.json

The two latency files and independent equity report preserve the 0 ms and 250 ms sensitivity cases and 0–1000 ms ticker timing checks.
