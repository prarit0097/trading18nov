# Hummingbot #5983 PMM V1 alternate dates

The December 1, 2025 and March 1, 2026 ETH spot sessions independently produced one complete one-sided maker fill. December added one ETH and March sold one ETH from separate seeded inventory. Each replay retained the original 1% spreads, one-base-unit size, 30-second refresh and 60-second native cooldown. The days are separated by a gap in the strategy's historical quote input.

The [market ranking](minute-volatility-screen.json) records 42 Binance one-minute archives and the two-minute price envelopes used to choose dates. It ranks ETH and BTC separately. Exact scoring depends on subsequent signed prints and causally visible quotes. Data references and the verified output hashes are in the [report](../nonpine-round80-hummingbot-pmm-v1-5983.json).

Stage both dates under a scratch folder with the ranking JSON at its root. Use `feb-ETHUSDT-quotes.csv.gz` and `feb-ETHUSDT-trades.csv.gz` under each date directory, with official ZIP and checksum names unchanged. Use the existing [Round 79 order replay](../round79-pmm5983/replay5983.py) and [pinned source adapter](../verify_pmm5983.py). Run:

```text
python replay5983_alternate.py --base <round79-replay> --prior <round64-verifier> --sources <round64-source-folder> --date <date> --market <scratch>/<date> --output <scratch>/<date>/replay-first.json
python replay5983_alternate.py --base <round79-replay> --prior <round64-verifier> --sources <round64-source-folder> --date <date> --market <scratch>/<date> --output <scratch>/<date>/replay-repeat.json
python verify5983_alternate.py --base <round79-replay> --prior <round64-verifier> --history <scratch> --output <report>
```
