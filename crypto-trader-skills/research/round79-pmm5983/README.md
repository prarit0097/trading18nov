# Hummingbot #5983 PMM V1

February 1, 2026 was replayed on both Binance BTC/USDT and ETH/USDT spot books. The pinned controller uses the original 1% quotes, amount of one base unit, 30-second refresh and 60-second post-fill cooldown. The test uses explicit numeric-equivalent spreads and a 250 ms exchange receipt model.

Stage the [Round 64 inputs and verifier](../verify_pmm5983.py) and the [new archive files](../nonpine-round79-hummingbot-pmm-v1-5983.json) in scratch. Save the quote and trade gzip files as `feb-<SYMBOL>-quotes.csv.gz` and `feb-<SYMBOL>-trades.csv.gz`. Keep the original Binance ZIP and checksum names. Run each BTC and ETH replay twice, using the `first` and `repeat` output stems:

```text
python replay5983.py --prior <round64-verifier> --pins <round64-sources> --market <scratch> --asset <BTC-or-ETH> --output <scratch>/<asset>-first.json
python replay5983.py --prior <round64-verifier> --pins <round64-sources> --market <scratch> --asset <BTC-or-ETH> --output <scratch>/<asset>-repeat.json
python verify5983.py --prior <round64-verifier> --market <scratch> --output <report>
```

The verifier cross-checks all 41 independently archived print witnesses. The 1 ETH buy has no matched sale in the window. BTC has no fills.
