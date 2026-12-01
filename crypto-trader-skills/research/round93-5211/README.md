# #5211 author report lineage

The original FMZ publication uses Binance BTCUSDT perpetual, daily candles and a 1h base. Its Pine v1.2 logic issues a 20% TP1 at 1% plus a distinct trailing exit and an ATR close. The prior public FMZ chart exposes summary figures with insufficient data to reproduce native order reservations, the effective fees or the complete account ledger. Its public settings omit a saved exchange fee. The audit supplies new exact author reports from a separate platform and identifies which parts of #5211 they can corroborate. [FMZ publication](https://www.fmz.com/lang/en/strategy/436221), [FMZ backtest configuration](https://www.fmz.com/user-guide/backtesting-system/backtest-configuration-and-saving).

| Saved TradingView study | Instrument | Closed | Winners | Fill legs | Exit distribution |
| --- | --- | ---: | ---: | ---: | --- |
| Customizable HTF MACD Strategy v1.2 | KuCoin FTM3SUSDT, 15 min | 421 | 372 | 842 | 400 trailing stops, 21 market closes |
| Customizable HTF MACD Strategy v2.0 | KuCoin ETH3SUSDT, 1 min | 79 | 68 | 158 | 68 trailing profit exits, 11 market closes |

The TradingView author introduces a TP1 switch in the v1 release notes. The saved backtest sets it to false and every position closes in one full exit. v2 uses an inverse leveraged ETH token, a fixed stop and a trailing profit order. Both reports embed full closed-trade records with separately saved order fills. They verify alternate strategy behavior under native TradingView assumptions. They leave simultaneous enabled TP1 and trailing reservation on FMZ unverified. [Author v1](https://www.tradingview.com/script/X4Ix7Tbw-Customizable-Non-Repainting-HTF-MACD-MFI-Scalper-Bot-Strategy/), [Author v2](https://www.tradingview.com/script/GOvvlTUT-Customizable-Non-Repainting-HTF-MACD-MFI-Scalper-Bot-Strategy-v2/).

The JSON records native USD net P&L, commission and marked drawdown, plus independently computed closed-equity drawdown based on each saved trade. Raw USDT per-fill price and fee arithmetic appears separately. The market is quoted in USDT and the strategy account is USD. TradingView documents conversion using a historical daily cross rate. The report distinguishes a factor implied by net P&L from an externally verified FX source. Both simulations use zero configured slippage. Huge order sizes in the saved charts provide no executable capacity evidence. [TradingView currency and strategy properties](https://www.tradingview.com/pine-script-docs/v5/concepts/strategies/#currency).

The predecessor WunderTrading publishes a distinct BTC perpetual 1h configuration with 50% TP1 and 2.5% trailing input. ChaoZhang’s separate v1.5 FMZ publication uses different dates, fees and a distinct trailing profit rule. These related runs preserve lineage, leaving FMZ #5211 unscored. [WunderTrading BTC profile](https://help.wundertrading.com/en/articles/5246468-macd-mfi-crypto-trading-bot), [FMZ v1.5 sibling](https://www.fmz.com/strategy/426493).

## Reproduce

Save the two public author pages as author5211-v1.html and author5211-v2.html beside the scripts. Full HTML contains other unrelated studies, so keep the pages local. The saved inputs' hashes are in the JSON. A later retrieval may have a different HTML hash because of dynamic site state. Compare study IDs, parameters, closed ledgers and aggregate outputs before relying on a later retrieval.

~~~powershell
python verify_author5211.py
python audit_author5211.py
~~~

Both scripts are local and use the Python standard library. No account or order access is required.
