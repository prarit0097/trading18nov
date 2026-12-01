# Hummingbot Hedge #5994 on three BTC sample days

The pinned Hummingbot startup and value-mode strategy executed in an offline host with the publisher test's 1 BTC KuCoin balance, 0.5 BTC Binance spot balance and −1 BTC Binance futures position. The verified spot and futures books offered visible capacity for three initialization sells and one further 0.001 BTC sell. July's largest positive buy difference was 0.0007951859445172252 BTC, which rounded below the 0.001 BTC lot. The position ended at −1.501 BTC after the additional sell and its modeled funding credit of 0.0053408701603020159 USDT. The Binance regular taker fee modeled on that order was 0.02892330 USDT.

| UTC sample | Causal decision slots | Modeled fills | Anchor / terminal BTC | Independent funding rows |
|---|---:|---:|---:|---:|
| 2026-06-01 | 1,427 | 1 | −1.500 / −1.500 | 3 |
| 2026-07-01 | 1,439 | 2 | −1.500 / −1.501 | 3 |
| 2026-08-01 | 1,355 | 1 | −1.500 / −1.500 | 3 |

Each run had 1,439 scheduled minute decisions. The filter skips decisions where any of the three books is over five seconds old by collector receive time. Modeled orders arrive 100 ms after the strategy decision. The first fill sets the adjustment anchor, so only later opposing fills that return to it could realize an adjustment. The four modeled fills were all sells. No net closed return or closed drawdown is available. October 2026 is the date of the Binance precision witness applied as a documented assumption to the earlier sessions. Seed collateral and basis are the publisher's test values. The public Bybit testnet configuration has different connectors and omits the portfolio inventory quantities.

## Reproduce

Use Python 3.13 with pandas 2.2.3, Pydantic 2.12.5 and PyYAML. Set `ROUND66` to a scratch directory with the source inputs staged by `research/stage_hedge5994.py` and `research/verify_hedge5994.py` beside them. Retrieve the nine quote archives and the three funding JSON responses using the filenames and URLs in the report. Keep the archive files in this directory or use the replay scripts' `--data` option. Verify their SHA-256 before execution. Run the following with the archived inputs next to the scripts.

```text
python replay_hedge5994.py --round66 ROUND66
python verify_round100_hedge5994.py
python assemble_round100_hedge5994.py
```

The main replay executes the hash-checked Hummingbot source with local exchanges substituted for network calls. The independent verifier reconstructs the sampled quotes using a separate parser and recomputes strategy sides, lot and price limits, full visible capacity, modeled fees and funding. The two intermediate JSON receipts are embedded in the canonical report.
