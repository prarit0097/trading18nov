# Hummingbot #5987 D-Man Maker V2

The fixed 1-second delay model closed two ETH ladders. The parallel 250 ms run lacked enough displayed size at the first bid for its full second exit. The two execution settings share the same historical window, source configuration and venue rules. [Verified result](../nonpine-round77-hummingbot-dman-maker-5987.json)

Stage the [Round 76 inputs](../round76-dman5987/README.md) and the Tardis derivative-ticker archive for Binance ETHUSDT on February 1, 2026 as `eth-feb-derivative_ticker.csv.gz`. In the source folder also place the Round 76 diagnostic JSON, the official aggregate trades ZIP and its checksum. Create a scratch output folder and run:

```text
python stage_dman5987.py --source <round76-inputs> --target <window>
python replay_dman5987.py --diagnostic <round76-diagnostic-script> --host <round69-grid-verifier> --original-host <round69-grid-inputs> --sources <round76-inputs> --window <window> --metadata <dated-futures-exchange-info> --output <first-receipt>
python replay_dman5987.py --diagnostic <round76-diagnostic-script> --host <round69-grid-verifier> --original-host <round69-grid-inputs> --sources <round76-inputs> --window <window> --metadata <dated-futures-exchange-info> --output <repeat-receipt>
python verify_dman5987.py --first <first-receipt> --repeat <repeat-receipt> --window <window> --agg <binance-aggTrades.zip> --output <report>
```
