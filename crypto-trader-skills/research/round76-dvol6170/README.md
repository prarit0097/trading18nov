# Deribit #6170 BTC options and DVOL

The fixed intraday replay uses the first-party ATM straddle and opposing dollar-vega hedge sizing example. The model waits for all three order books to rehydrate after a reconnect. It applies six marketable IOC fills and exits at the predeclared 07:55 UTC decision. [Publisher example](https://insights.deribit.com/industry/decoding-option-flows-q2-2023/) · [Evidence](nonpine-round76-deribit-dvol-fixed-intraday-6170.json)

Run `python verify_round76_dvol_6170.py` in this directory. The compact evidence includes the executable quote path, order book state, reconnect handling and fee inputs checked by the verifier. The original source's dynamic rebalancing rules remain unverified. The consolidated workbook uses closed-cycle drawdown for comparability. The report also records separate sampled executable and native mark drawdown.
