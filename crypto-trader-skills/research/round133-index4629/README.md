# FMZ #4629 BTC and ETH two-symbol replay

The published trade-symbol argument accepts `BTC,ETH`. BTC supplies the benchmark and participates in the two-symbol index. A source-faithful ETH-only configuration raises a missing BTC error. Unchanged Python with an ordinary namespace fails earlier because the source uses `json` without importing it.

The scored offline test adds only `import json`. The verifier compares the syntax trees of every original statement and runs the complete main loop over the inherited November 1, 2021 two-hour Binance quote window. It uses a fresh, flat USDT wallet and supplies public account and position response shapes documented by the venue. The exact runtime and a separate decimal calculation both keep the two symbols' targets strictly inside the authored ±20 USDT gates. All 1,440 polls complete without a single order request. Fees, funding, realized P&L and drawdown remain zero on the flat modeled wallet. The 24-symbol conditional ETH fills from earlier rounds still require their own signing and portfolio evidence.

Reuse the staged [Round 110 quote and source inputs](../round110-4629/reproduce4629.md), the two archived exchange-info responses, and the [Round 131 native-capacity report](../round131-lifecycle/round131-4629-native-ioc-evidence.json). Fetch the [November Binance API specification](https://web.archive.org/web/20211103091620id_/https://binance-docs.github.io/apidocs/futures/en/) into scratch if absent. Use Python 3.11 or later with Beautiful Soup.

```powershell
python -B verify_pair.py '<absolute repository research folder>' '<Round 110 portfolio folder containing source4629.md and extended-quotes>' '<Round 110 filters folder with both exchangeInfo bodies>' '<absolute path to round131-4629-native-ioc-evidence.json>' '<absolute path to binance-2021-archive.html>'
```

The verifier performs no network or account operations. Its order-dispatch stub fails if any run reaches `exchange.Go`. The separate diagnostic JSON preserves the two unchanged startup outcomes.
