# FMZ #1847 legacy BTC spot reversal

The 2014 FMZ source places marketable and resting limits, adds to a position, and can reverse when it lacks free assets. This test uses the unchanged published script and four fixed ten-minute intervals on December 1, 2020. The inputs carry the author's numerical distances into USDT with the earlier research settings of 10,000 USDT and 0.1 BTC starting inventory, plus 5.9 bp modeled fees. A direction-preserving 0.01 USDT price tick and 0.000001 BTC quantity step, a 10 USDT minimum notional, 250 ms placement latency and immediate cancellation are modeled. [Author publication](https://www.fmz.com/strategy/2406) · [Earlier affordability analysis](../fmz-round39-1847-evidence.json)

In the initial touch-only replay, all sessions retained inventory. The source still logged 47 closes, because its close flag permits a residual within the configured minimum and can reset its reference account. An independent five-level audit found additional reachable depth in 267 of 291 partially executed marketable orders in that replay.

The five-level replay allows a sweep only with a prior matching top quote and depth no more than 250 ms old. One window restored 0.1 BTC and finished with zero orders after 85 modeled fill receipts. The other three hit an unverified depth transition before flat settlement. The workbook scores only the completed cycle, with 10.79824284 USDT gross, 47.67265470 USDT modeled fees, and −36.87441186 USDT net. The evidence preserves the source's own profit messages, marked drawdown, open inventory and missing depth receipts separately. [Sealed evidence](fmz-native-round84-1847-legacy-depth-evidence.json)

## Reproduction

Keep the strategy archive, offline Node executable and market data in a scratch layout. The pinned FMZ strategy zip comes from the earlier catalogue source. The full-day top quote, signed trade tapes, official signed trade ZIP and checksum are the [Round 81 public market inputs](../round81-pmm5983/README.md). Save the five-level Binance snapshot gzip from the URL recorded in the evidence.

```text
python stage1847.py <round81-market-directory> <pinned-fmz-source-zip>
python stage_depth1847.py BTCUSDT-book5-2020-12-01.csv.gz
```

Use the [offline launcher](../round69-bybit1101/sandbox.ps1) with `Root` set to scratch and `Script` to `replay1847.cjs`. Pass `-Argument 'first1847.json'`, then `'repeat1847.json'`. For the deeper replay pass `-Argument 'depth1847.json depth'` and `'depth1847-repeat.json depth'`. Run `python verify1847.py <official-Binance-trades-zip> BTCUSDT-book5-2020-12-01.csv.gz` to join market receipts, recompute costs and reproduce the sealed evidence.
