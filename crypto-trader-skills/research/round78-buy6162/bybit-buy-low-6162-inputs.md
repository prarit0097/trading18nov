# Bybit BTC Buy Low historical reconstruction

The sealed evidence uses the July 9–10, 2026 BTCUSDT Spot print archives and current issuer guide. Official public sources are linked in the evidence JSON. The active holdings and order history screenshots supply the product facts, and the archived trade prices are independent of the displayed scenario.

Run `python verify_bybit_buy_low6162_r78.py INPUT_DIRECTORY` against the captured files to recompute the report. The verifier needs the issuer guide HTML saved as `help2026.html`, unique help article URLs in image order under `other_urls` in `help2026-assets.json`, original guide PNGs under the numbered filenames, and the issuer PDF saved as `current-dual-terms.pdf`. Each source file hash is in the report. The images are retained separately from the public evidence package.

The three spot gzip inputs are downloaded from the named issuer public archive files. The public 1-minute Bybit Spot requests use start-inclusive and end-exclusive UTC intervals. Pass `limit=100` and ending Unix milliseconds as the end time minus one millisecond.

| Capture key | Instrument | UTC interval |
| --- | --- | --- |
| entry1 | BTCUSDT | July 9 2026 02:40–02:41 |
| entry2 | BTCUSDT | July 9 2026 03:13–03:16 |
| settle | BTCUSDT | July 10 2026 07:29–08:01 |
| control-MNT | MNTUSDT | March 4 2026 07:29–08:01 |

Each interval was requested on `api.bybit.com`, `api.bybitglobal.com`, and `api-testnet.bybit.com` via `/v5/market/kline`. The resulting raw captures are named as `CAPTURE_KEY-HOST.json`. Response timestamps may vary on re-download. Capture `/x-api/compliance/v1/wall/site-legal-terms?category_name=service-specific-terms` once from `www.bybit.com` and once from `www.bybitglobal.com` for the legal PDF mapping, labeled `category-HOST.json`.

Reference the guide URL directly to review its captioned images. The automatic verifier reproduces price and payout calculations from the reviewed numeric transcription and checks captured file hashes. The contemporaneous 200 USDT payout preview checked separately used a different strike and remains outside the two authored historical variants. The manual image review confirms the pictured active status and missing BTC settlement credit fields. This reconstruction does not require account access or external orders.
