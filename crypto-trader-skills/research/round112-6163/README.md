# December Bybit ETH Sell High fixing

Both Bybit public endpoints report the same 31 closed one-minute ETHUSDT candles. The official 30-minute fixing window and the enclosing 31-minute comparison both range from 1,664.64 to 1,680.77 USDT. Their highs remain below 1,700. For the frozen public quote, that price branch would return the original asset, ETH.

At the offered annual rate and 0.009 ETH principal, the indicative standard-fee payout is 0.0090752370929589 ETH before venue rounding. The independent check uses exact fractions for the 8-hour term. A public quotation cannot verify a submitted order, a confirmed rate or a realized credit. No order was placed for this check. [Bybit product terms](https://www.bybit.com/en/help-center/article/FAQ-Dual-Asset) · [Bybit public candles](https://bybit-exchange.github.io/docs/v5/market/kline)

Run the [Round 109 verifier](../round109-6163/README.md) on the frozen public offer to recover both endpoints' candle observations. Then run verify6163_independent_maturity.py using --reference for the frozen quote and --captures for the directory containing both candle files. The verifier writes its report beside the script, so run it from a scratch copy. The report's derived candle values remain comparable on later fetches, while server time fields can change raw response hashes.
