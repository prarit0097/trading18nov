# #1201 Argus public publication and catalogue check

The public FMZ page exposes the historical endpoint in the strategy source and links two PNG illustrations. The PNGs contain only the image header, compressed pixel data and end marker. Their checksums pass and nothing follows either end marker. The public catalogue mirror repeats the same endpoint and points back to FMZ. Neither page links a structured score attachment. [FMZ publication](https://www.fmz.com/strategy/201665) · [Public catalogue entry](https://blog.simonliu.cn/html/strategies/en/strategies/s-c9937155/)

The FMZ page retains a reader’s bare `404` comment with a displayed timestamp of March 16, 2022 at 21:34:56. The display timezone and first outage time remain unknown. A separate Datadata account uses the display name Zero, with no verified identity link to the author. Its public query is a BTC/USDT candle display, and the listed datasource is Binance and OKX depth and trade data. [Datadata profile](https://www.datadata.com/1285055670) · [Candle query](https://www.datadata.com/queries/fzv7-CXRUHGbuN5JeZ8hDirZ2n) · [Datasource schema](https://www.datadata.com/datasources/a030-tick)

Use Python 3.11 or later from the directory containing the verifier. Run `python -B verify-1201-public-assets.py .` to retrieve missing public inputs and verify them. The Datadata datasource schema is a rendered public-page witness. The direct raw fetch returned HTTP 429. Public HTML byte hashes may change when the sites update. Use the SHA-256 values in the report’s receipts to compare snapshots.

Scoring still requires the original hourly BTC probabilities for October 1, 2019 through April 21, 2020 and the clock when each value became available. The provider documents the prediction card time as the last-news time. [Provider documentation](https://www.quantinfo.com/Argus/)

