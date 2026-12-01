# FMZ #4650 native terminal short and order-sizing evidence

The 2023 publisher's chart and the archived FMZ manual give enough evidence to reconstruct a plausible final position, including an exact match to the displayed margin and floating loss. The preceding closed trade ledger remains unavailable. [Publisher and archived source](https://web.archive.org/web/20231206180135id_/https://www.fmz.com/strategy/431665) · [Native screenshot](https://www.fmz.com/upload/asset/d761aeb2d9d27ca74e.png)

## Original code and dated settings

The pinned Pine v4 matches the December 2023 archived publication. It sets a long limit 5% below the three-day average of daily OHLC4. The declaration uses 100% of equity for the long when size is omitted and disables pyramiding. The Take and Stop commands pass explicit zero as short entry quantity. Their prices are 5% above and 2% below average entry price, and both are canceled when the position is flat. The publisher's prose describes protective exits and also describes an SMA-zero short signal missing from the executable code.

The July 26, 2023 copy of the official Pine manual links a settings image with Bar mode, Default Open Lot 1, Minimum futures volume 1 and Leverage size 10. These are documented template settings. The manual limits the default-size rule to omitted order sizes, so it does not settle how that generation of the Pine planner handled explicit zero. The linked original Noro TradingView page returned 404 across six locale routes, and the checked exact and wildcard archive endpoints yielded no capture. Other Noro ShiftMA releases are different sources. [Archived FMZ Pine manual](https://web.archive.org/web/20230726054557id_/https://www.fmz.com/bbs-topic/9293) · [Contemporaneous documented template](https://www.fmz.com/upload/asset/28e144a607cf6db6c50f6.png)

## Terminal short reconstruction

- All nine visible red short-position stretches have the same four-pixel height while visible long heights vary. The last red stretch persists from the last volume event to the right edge. Its upper red short marker is on the September 11, 2023 chart candle, following the September 1 long marker.
- With one BTC and documented 10× leverage, multiplying native margin of 2,496.1199 USDT by 10 gives an implied short entry price of 24,961.199. Adding the 9,767.301 USDT open loss gives 34,728.50, exactly the BTCUSDT hourly open on November 7 at 16:00 UTC. The last displayed chart candle is a separate partial November 8 bar. The upper stop and target lines corroborate the implied entry price at chart resolution.
- The independently checked September 11 14:00 UTC hourly low is 24,961.20. Two seller-aggressor prints at 14:49:51.089 UTC total 2.198 BTC at the observed price. An FMZ synthetic-tick reconstruction reaches the low at 14:46 UTC. The illustrative 0.001 spread difference gives the native-implied 24,961.199. The raw tape locates the underlying exchange low and its liquidity, while the lower simulator quote and combined reversal remain inferred.
- Fitting the price sensitivity of the later native P&L line gives about −0.976 BTC across 48 raster readings. The fitted session boundary lies eight hours before midnight on the rendered date axis. This corroborates a roughly one-BTC short and the valuation boundary independently of the screenshot's exact margin formula.

[FMZ synthetic-tick algorithm](https://www.fmz.com/bbs-topic/9127) · [FMZ matching and margin](https://www.fmz.com/user-guide/backtesting-system/backtest-modes-and-order-matching) · [Binance archive schema](https://github.com/binance/binance-public-data)

## Replay boundary

The plausible completed UTC / next-hour protection replay gives the exact inferred terminal price, size, margin and floating P&L. It yields 63 events against 59 in the native screenshot, 119.939875 USDT worse realized P&L and 15.553915 USDT higher modeled fees. Its +931.594059 USDT modeled funding is close to the +930.974077 USDT unassigned native cash movement, whose components remain unknown. The final-short-only sensitivity is about +203.04 USDT using official hourly marks. Alternative tested paths and direct literal-zero controls are retained separately. No branch supports a verified full backtest or scored win rate and drawdown for the original source.

## Reproduce

With Python, Requests and Pillow available, run the stage, model and verifier scripts from the same directory. The staged ZIP archives are all verified against Binance's published checksums.

1. `python stage_4650_r91.py`
2. `python model_4650_r91.py`
3. `python verify_4650_r91.py`
