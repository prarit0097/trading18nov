# Bybit BTC Buy Low #6162 illustrated holdings and historical maturity

Bybit's public Help Center figures show two BTC-USDT Buy Low positions for 100 USDT each, target 61,000, and a one-day term. The holdings screen gives 107.71% APR at July 9, 2026 02:40:55 UTC and 119.25% APR at 03:15:34 UTC. The order-history screen shows the same pair, target, amount and duration one second earlier, with blank settlement prices and receiving accounts. The later purchase sequence shows four different rates across the initial estimate, confirmation prompt, success notice estimate and holdings. The quoted 119.25% is read manually from the original image because OCR dropped the leading digit. The publisher pages do not show a unique identifier or establish the depicted backend environment. [Official Bybit help article](https://www.bybit.com/en/help-center/article/How-to-Get-Started-With-Dual-Asset), [Holdings figure](https://testnet.bybit.com/common-static/cht-static/help-center-svc/article/684f37584066dbf91a75c392ce9f1320.png), [History figure](https://testnet.bybit.com/common-static/cht-static/help-center-svc/article/c6e33c3d2c20f3de2079198dbfec86d3.png).

The later success figure shows July 10 at 07:59 UTC for settlement and 08:29 UTC for estimated receipt. The earlier order's maturity is inferred from the shared one-day product, since its timestamp is clipped. Bybit's public BTC tape had 10,746 prints between 07:27 and 08:03 UTC, with an exact 63,913.50–64,045.70 USDT range. The minute spot extremes agree on that full interval, and the separate minute index range is 63,907.42–64,037.22. Both the normal 07:30–08:00 and the screenshot-aware 07:29–07:59 fixing windows remain above the 61,000 strike in every recovered input. The applicable documented payoff therefore retains USDT if these illustrated contracts settled under that rule. The standard one-day calculation gives 100.29509589 and 100.32671233 USDT, which sum to 200.62180822 and reproduce the displayed 200.62 estimate at two decimals. [Bybit payoff rules](https://www.bybit.com/en/help-center/article/FAQ-Dual-Asset), [Public BTC spot trade archive](https://public.bybit.com/spot/BTCUSDT/), [Successful subscription figure](https://testnet.bybit.com/common-static/cht-static/help-center-svc/article/21ee7ce819411badb752113a4d7b068f.png).

Three unrelated MNT rows on the same publisher history screen have actual settlement values. At their inferred next-day maturity clocks, four index-candle estimator/window combinations with four-decimal truncation match all three displayed values. The match does not uniquely determine the averaging rule or verify an exact BTC oracle. The BTC record remains pending. A terminal product-level fixing, receiving account, credited amount and charges are still needed before reporting a realized result. [Bybit order schema](https://bybit-exchange.github.io/docs/v5/finance/advanced-earn/dual-asset/order), [Bybit position schema](https://bybit-exchange.github.io/docs/v5/finance/advanced-earn/dual-asset/position).

## Reproduction

`verify_buy_6162_r96.py` checks the pinned public guide figures and archived market files, analytically reconstructs the two conditional payouts, and writes the canonical JSON. `compare_spot_6162.py` independently reconstructs trade-level time-weighted, volume-weighted and simple price statistics and compares exchange minute candles across two issuer domains.

The staging scripts in the research directory fetch public pages and archive files. The canonical report records URLs and SHA-256 hashes. Archived figures, pages, and compressed trade files stay in scratch. The image served from `testnet.bybit.com` is a public static illustration and did not require any account access.

```powershell
python collect_guides_6162.py
python inspect_issuer_images6162.py
python stage_july_market_6162.py
python stage_images_mnt6162.py
python verify_buy_6162_r96.py --output independent-6162.json
```
