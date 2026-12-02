# FMZ #1384 BTC and ETH FDUSD listing replay

The unchanged published strategy ran from the August 4, 2023 Binance spot listings until it returned naturally for each configured pair. It attempted five market buys and one market sell for each pair under both the event clock and the fixed 250 ms print-release control. The documented live-adapter precision truncated every requested amount to zero. Both tests ended with the original 200 FDUSD and zero starter asset holdings. The realized ledger is denominated in FDUSD, with zero fees, zero P&L and no applicable win rate. The separate DAR/USDT response fixture demonstrates that the same source can return with zero base inventory following synthetic fills. It provides no historical DAR fees, P&L or fill evidence.

The raw Binance trades were all matched by aggregate ID intervals, price, time, quantity and maker side to the archive's aggregate trades. The first trade IDs were zero at the announced opening time. Their prices also match the open fields in two captured issuer trading pages. The scoped result uses the documented FMZ live contract, the original source and its 200 default. It uses the last published trade as the causal ticker proxy. The 2023 production connector, actual response timing and original DAR orders remain unverified.

Save the [pinned publisher Markdown](https://raw.githubusercontent.com/fmzquant/strategies/7853bb2bf262c4567ac238d3552d97f0e50cb801/%E5%86%B2%E5%B8%81%E5%AE%89%E6%96%B0%E4%B8%8A%E5%B8%81%E5%BC%80%E7%9B%98.md) as `1384.md` in a scratch directory with the three scripts. Use Python 3.11 or newer and Beautiful Soup.

```powershell
python -B collect.py
python -B capture_archives.py
python -B verify.py --control '<absolute research path>/round110-1384/verify_listing1384_quantity.py'
```

The collector reads public sources. The verifier reads only local files and invokes the earlier positive-response fixture. Raw inputs stay in scratch. The report stores checksums and exact source URLs.
