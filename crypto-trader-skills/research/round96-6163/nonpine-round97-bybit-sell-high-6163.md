# Bybit ETH Sell High #6163 native quote verification

Two Bybit production domains returned six ETH-USDT Sell High products, covering regular and VIP versions of eight-hour, one-day and three-day terms. Each domain returned 52 direction-specific strikes with rate, maximum subscription quantity and expiry. The archived public product and quote calls did not require account access. [Bybit product schema](https://bybit-exchange.github.io/docs/v5/finance/advanced-earn/dual-asset/product-info), [Bybit quote schema](https://bybit-exchange.github.io/docs/v5/finance/advanced-earn/dual-asset/product-quote).

Ordinary eight-hour product 164529 showed a nearest strike of 1,700 USDT per ETH at approximately 15:30:39 UTC on December 1, 2026. The two references were 1,697.10 and 1,697.09 USDT, placing the strike about 0.171% above their contemporaneous prices. Both hosts returned exact rate integer 915384631, equivalent to 915.384631% annualized. The minimum input was 0.009 ETH. The maximum quote size and expiration timestamps differed while the rate and strike agreed. Both returned product maturity December 2 at 07:59:59 UTC and the expected transfer date at 08:19:59 UTC. Separate issuer spot and index candles contain both reference prices. [Ordinary public quote](https://api.bybit.com/v5/earn/advance/product-extra-info?category=DualAssets&productId=164529), [Public market data](https://bybit-exchange.github.io/docs/v5/market/kline).

The conditional calculation applies the offered annualized rate to the documented eight-hour fraction on a 365-day base. It produces an ETH branch below the strike and a USDT branch at or above the strike. The source and result values are in the JSON. An issuer policy effective July 22, 2026 documents a 30-minute spot average before 08:00 UTC and currently carries no separate subscription or redemption charge. Funded terms, accepted rates, final cash flows and any changed charges require order-level evidence. [Bybit terms](https://www.bybit.com/common-static/compliance/legal/BYBIT/bf25b3dc46f6202a02c4f14b54682151.pdf), [Bybit payout FAQ](https://www.bybit.com/en/help-center/article/FAQ-Dual-Asset).

Nine archived offer snapshots and current localized guides did not yield a matchable completed ETH Sell High order. Nine apparently different localized figure URLs point to the same English image bytes. The official December 2023 BTC and 2026 MNT examples and the approximate 2021 ETH participant payout stay separate. The publisher's public API fixture for ETH-USDT proves its own direction is Buy Low and its order and position were still pre-settlement. Its actual settlement price is blank and amount is zero. [Issuer guide](https://www.bybit.com/en/help-center/article/How-to-Get-Started-With-Dual-Asset), [Order schema](https://bybit-exchange.github.io/docs/v5/finance/advanced-earn/dual-asset/order), [Position schema](https://bybit-exchange.github.io/docs/v5/finance/advanced-earn/dual-asset/position).

The outcome remains pending for a verified accepted ETH Sell High order with the applicable settlement reference, credited amount and fees. There are no scored trades in this packet.

## Reproduction

Use the capture directory and exact preserved snapshots. The original public quote call is time-sensitive and later requests return a different quote. The verifier reads the prior R84 issuer PDF and R96 image receipts to check continuity. Keep raw upstream pages, images and quote files outside publication.

```powershell
python verify_6163_r97.py --output independent-6163.json
```
