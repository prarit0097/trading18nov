# FMZ #3952 accepted daily timing replay

The earlier source author's public question and accepted answer identify how to use the two prior confirmed daily closes. Applying that timing to the FMZ version preserves its flat exits. The upstream code reverses positions and remains a separate control. The compiled FMZ compatibility variants agree on the tested orders and indicators. [Accepted timing](https://stackoverflow.com/a/68884338) · [FMZ source](https://www.fmz.com/strategy/426842)

The closed BTC and ETH positions use modeled fees and funding. Eight modeled orders were reconciled to signed public trade quantities after the decision boundary. Both assets ended with a residual short, measured separately from closed-trade win rates and drawdown. The literal legacy parser and hosted behavior remain unverified. [Evidence](fmz-native-round86-3952-source-accepted-timing.json)

Run `python stage_3952.py` in the scratch directory to recover and verify the public source, Pine Compat wheel and price inputs. Use the [offline Python launcher](../nonpine_sandbox.ps1) for `engine_smoke3952.py` and `native_3952.py` with the local runtime. Run `python tape_3952.py` and `python build_3952_report.py` to independently validate the signed archive and regenerate the scored result. The evidence lists source and raw archive digests.
