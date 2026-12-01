# Deribit #6170 terminal hedge diagnostic

The source defines an initial vega pairing. Using synchronized first-day displayed quotes and official deliveries, the report measures two hypothetical hold-to-expiry orientations. It also measures executable-side quotes available on the first day. A scored backtest still requires a prospective curvature trigger, a hedge and roll policy and a complete joint mark path. [Diagnostic report](../nonpine-round69-deribit-dvol-hedge-6170.json)

Copy the report, the workbook decision JSON and `verify_dvol_6170.py` into one scratch directory. Run the verifier with Python and Requests. It downloads the referenced public trade archives, displayed quotes, derivative tickers, delivery data and DVOL settlement window, then checks the original joins and payoff math independently. The workbook companion records zero scored rows.
