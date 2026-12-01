# OctoBot #6010 BTC spot market making

The shipped 3-bid and 3-ask settings use a 2% to 10% spread and a local reference price. The pinned upstream test supplies the BTC/USDT market metadata and 10 BTC plus 1,000 USDT starting portfolio. The supported OctoBot backtest launcher disallows this trading mode, so this replay uses an offline adapter for the original distribution, producer, and consumer methods.

The replay uses the December 1, 2020 10:00–14:00 UTC signed-print and quote history. A one-second sampled ticker close is the latest received trade. The modeled order actions run in the original plan sequence with 250 ms receipts. BTC fees are deducted from bought BTC and sell fees from received USDT. Independent checks validate each print's signed capacity, each order's quote, and the balance reservations.

FIFO disposal first consumes the seeded BTC and then recorded acquired lots. Realized scores cover fully disposed acquisition orders. The report separately preserves the whole marked portfolio, unknown seeded acquisition costs, unmatched holdings and orders.

## Reproduction

Stage the pinned source and dependency filenames from the [evidence report](../nonpine-round82-octobot-market-making-6010.json). The mode and config come from the [pinned OctoBot-Tentacles directory](https://github.com/Drakkar-Software/OctoBot-Tentacles/tree/f0ebe0c14db0928e50c2e39ea68e2ff9f427f765/Trading/Mode/market_making_trading_mode). The Decimal order adapter and ticker updater come from the [OctoBot trading package at the launcher evidence revision](https://github.com/Drakkar-Software/OctoBot/tree/fe09c9585519a41b420329ebe71bf867c64e8f32/packages/trading/octobot_trading). Stage the [Round 81 BTC archives](../round81-pmm5983/README.md) and official BTCUSDT 1-minute ZIP and checksum for November 30 and December 1.

```text
python replay6010.py --sources <source-folder> --market <round81-BTC-data> --prior-candles <Nov30-zip> --day-candles <Dec01-zip> --output <first-replay>
python replay6010.py --sources <source-folder> --market <round81-BTC-data> --prior-candles <Nov30-zip> --day-candles <Dec01-zip> --output <repeat-replay>
python verify6010.py --first <first-replay> --repeat <repeat-replay> --market <round81-BTC-data> --market-verifier <Round81-verify5983_stress.py> --output <evidence-report>
```
