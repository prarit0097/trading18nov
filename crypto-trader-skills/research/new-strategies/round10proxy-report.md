# Binance forced-liquidation snapshot test

The frozen four-asset rule produced 170 synchronized signals across 7,512 covered five-minute decisions. Every signal exceeded the allowed margin before fees. The account model therefore admitted zero baskets. Win rate, realized profit and loss per trade, and drawdown on traded capital have no observations. The separate [price-movement diagnostic](round10proxy-markouts.md) examines what followed those signals.

| UTC block in 2024 | Dates with all four daily files | Covered decisions after funding exclusions | Four-asset signals | Lowest to highest initial margin, USDT before reserves | Admitted |
|---|---:|---:|---:|---:|---:|
| April 1–15 | 15/15 | 3,234 | 113 | 130.90–181.11 | 0 |
| May 1–15 | 12/15 | 2,568 | 38 | 123.42–152.14 | 0 |
| June 1–15 | 8/15 | 1,710 | 19 | 145.35–167.51 | 0 |

The most permissive registered leverage was 5×. At the illustrative 136.80 USDT balance, the 80% allocation allowed 109.44 USDT including fee reserves. The least expensive signal still needed 123.42 USDT before reserves. Each signal required the same base quantities of 0.003 BTC, 0.03 ETH, 3 SOL and 3 XRP.

Of 180 requested daily COIN-M files, 163 passed the publisher checksum and 17 returned HTTP 404 for both the file and its checksum. All 12 monthly USD-M price files passed the publisher checksum. The 22,800 raw force rows yielded 11,400 retained distinct snapshots. We excluded clocks that depend on an absent archive. A one-minute lag between the latest eligible event time and the decision is assumed because the archive lacks live receipt times. The feed can omit intervening force orders. The rule measures only recorded snapshots and compares contract quantities within each inverse perpetual. [Official forced-order archives](https://data.binance.vision/?prefix=data/futures/cm/daily/liquidationSnapshot/) · [Official USD-M candle archives](https://data.binance.vision/?prefix=data/futures/um/monthly/klines/)

An independent implementation read the ZIPs again, verified all 175 publisher digests, reconstructed every covered decision and matched the signed four-coin proposals and individual margin floors. The BTC, ETH, SOL and XRP prices come from Binance USD-M. The test contains no Delta execution or account activity. See the [frozen rule](round10proxy-protocol.md), [replay](round10proxy.py), [source manifest and results](round10proxy-results.json), and [independent check](round10proxy-markouts.py).
