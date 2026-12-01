# FMZ #4756 liquidation reversal

The source's declared coin-collateral route and its embedded USD-M pair names give different signal bindings. The diagnostic replays the source's latest-message receive behavior separately for archived COIN-M and USD-M streams. It checks the source's reversal and failed-close paths offline. [Published strategy](https://www.fmz.com/strategy/323894) · [Evidence](../fmz-native-round76-4756-liquidation-reversal.json)

Copy the local scripts to scratch and run `python collect_liquidation4756.py --folder <scratch>`. Copy the detailed report into the same folder and run `python verify_liquidation4756.py --folder <scratch>`. The verifier uses Beautiful Soup and Node for the pinned source and offline callback checks.
