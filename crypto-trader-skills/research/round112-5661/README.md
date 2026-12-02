# KuMEX #5661 SDK and inverse BTC follow-up

All six publicly released `kumex-python` versions and all seven distributions resolve the source’s `kumex.client.Trade` import to the inspected limit-order method. The method passes a negative short size unchanged to the JSON request. KuCoin’s archived limit-order rules require a positive integer. The SDK propagates the two injected parameter-error responses in the offline check. The FMZ publication does not name the author’s exact installed version or include the external settings. No venue request was submitted in this test. [PyPI release index](https://pypi.org/pypi/kumex-python/json) · [Dated KuCoin rule](https://github.com/Kucoin/kucoin-futures-api-docs/blob/aaa0f168589f887f4496502ad4ad7546f9934f0c/source/localizable/index.en.html.md#limit-order-parameters) · [FMZ source](https://www.fmz.com/strategy/207155)

The six predeclared XBTUSDM month starts contained 38 first-second observations with 30 adjacent observed bars and 64 when non-trading bars are omitted within the 35-bar request. Seven May observations reach the negative-size short-cover branch, and both screens have zero below-band observations. The public issuer candle endpoint returned no rows for the six dates. The legacy Kitchen response, application poll time, and an original admitted lifecycle remain open. [Original inverse listing](https://www.kucoin.com/announcement/en-kumex-launches-the-contract-desk) · [KuCoin candle schema](https://www.kucoin.com/docs-new/rest/futures-trading/market-data/get-klines)

Run from the directory containing this README and the four scripts. Use Python 3.11 or later. The third argument to the final command is the pinned Markdown downloaded from [FMZ’s public source archive](https://raw.githubusercontent.com/fmzquant/strategies/7853bb2bf262c4567ac238d3552d97f0e50cb801/%E9%9C%87%E8%8D%A1%E7%AA%81%E7%A0%B4%E7%AD%96%E7%95%A5.md). The second argument is the public Round 106 verifier. The first three commands use public downloads, and the inverse replay runs offline.

```powershell
python -B verify-5661-sdk-family.py .
python -B stage-5661-inverse.py .
python -B stage-issuer-candles.py .
python -B verify-5661-inverse.py . ../round106-5661/verify_march_5661.py C:/scratch/5661.md
```

