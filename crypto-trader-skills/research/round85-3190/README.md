# FMZ #3190 ROC publisher run and marked drawdown

The original publisher chart starts at 50,000 USDT. One inferred BTC long remains open with 35,876.24 USDT position P&L at the screenshot valuation. The reproduced entry, size and opportunity clock reconcile the margin and commission fields. The reconstructed marked portfolio sampled at 16:00 UTC produced 20.0879% drawdown, which rounds to the published 20.088%. Continuous hourly marked drawdown is a different figure. [FMZ source and chart](https://www.fmz.com/strategy/435134) · [Evidence](fmz-native-round85-3190-publisher-capital-marked-drawdown.json)

The cash bridge uses public funding rates and available archived marks. Some exact funding marks remain unavailable. The visible result has zero closed trades and closed-trade scores remain pending. Run `python stage_3190.py` and `python build_3190_report.py` from the preserved scratch directory to reproduce the archived inputs and evidence.
