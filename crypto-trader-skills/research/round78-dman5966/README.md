# Hummingbot #5966 D-Man V3

The earliest qualifying ETH signal in the 09:00–14:00 UTC screen arrived at 10:39 UTC on February 1, 2026. The pinned controller's first source action uses the last 100 closed three-minute bars. The 2,000 USDT controller budget allocates 1,000 USDT to this executor. One 0.104 ETH rung filled under the strict signed-print rule, then the native 45-minute exit closed it. [Verified P&L and inputs](../nonpine-round78-hummingbot-dman-v3-5966.json)

Use Python 3.13, Pydantic 2.12.5, Pandas 2.2.3, NumPy 2.2.2 and pandas-ta 0.4.71b0 with the Pandas variance path. Stage the pinned Round 63 sources and `verify_dman5966.py`, including that script's indicator dependencies. Stage the [Round 77 market inputs and host](../round77-dman5987/README.md). The new official three-minute archive and its checksum go in the scratch window folder. Run:

```text
python replay_dman5966.py --prior <round63-inputs> --helper <round77-replay> --host <round69-grid-verifier> --original-host <round69-grid-inputs> --diagnostic <round76-diagnostic-script> --sources <round76-inputs> --window <scratch> --metadata <dated-futures-exchange-info> --output <first-receipt> --stage
python replay_dman5966.py --prior <round63-inputs> --helper <round77-replay> --host <round69-grid-verifier> --original-host <round69-grid-inputs> --diagnostic <round76-diagnostic-script> --sources <round76-inputs> --window <scratch> --metadata <dated-futures-exchange-info> --output <repeat-receipt>
python verify_dman5966_round78.py --prior-verifier <round77-verifier> --first <first-receipt> --repeat <repeat-receipt> --candles <eth-3m-archive.zip> --window <scratch> --agg <binance-aggTrades.zip> --output <report>
```
