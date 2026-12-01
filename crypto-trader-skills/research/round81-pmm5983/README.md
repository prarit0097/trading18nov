# Hummingbot #5983 original-spread spot PMM

The February, December 2025 and March 2026 tests left one-sided inventory changes. The December 1, 2020 stress sample gives both sides enough observed signed trade capacity for complete cycles. The original 1% spreads, one-base-unit size, 30-second refresh and 60-second fill cooldown were retained.

The earlier quote archive gaps occur outside the fills. The verifier checks causally visible quote age at each filled order's creation and simulated venue receipt, then reconciles all matched prints with Binance's official archive. It records the gaps and the separate unmatched BTC inventory sale. Period metrics count inventory cycles after the asset quantity returns to its starting level.

Stage the date folder and `minute-volatility-screen.json` under a scratch directory. Source URLs, file hashes and receipt evidence are in the [report](../nonpine-round81-hummingbot-pmm-v1-5983.json). Quote and trade gzip names are `feb-<SYMBOL>-quotes.csv.gz` and `feb-<SYMBOL>-trades.csv.gz`. Keep the official ZIP names and checksums. Use the [Round 80 date adapter](../round80-pmm5983/replay5983_alternate.py), [Round 79 order replay](../round79-pmm5983/replay5983.py) and [Round 64 pinned-source loader](../verify_pmm5983.py).

```text
python replay5983_stress.py --adapter <round80-adapter> --base <round79-replay> --prior <round64-verifier> --sources <round64-source-folder> --market <scratch>/2020-12-01 --asset <BTC-or-ETH> --output <scratch>/2020-12-01/<asset>-first.json
python replay5983_stress.py --adapter <round80-adapter> --base <round79-replay> --prior <round64-verifier> --sources <round64-source-folder> --market <scratch>/2020-12-01 --asset <BTC-or-ETH> --output <scratch>/2020-12-01/<asset>-repeat.json
python verify5983_stress.py --history <scratch> --output <report>
```
