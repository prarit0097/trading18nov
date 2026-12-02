# FMZ #4762 weekly OKX feasibility

The later published source accepts `Futures_OKCoin` with the `BTC_USD` pair and `this_week` contract selector. The earlier publisher version named 796 specifically. OKX BTC inverse weekly expiry contracts have 100 USD face value, settle in BTC and have a 0.1 USD price tick. FMZ documents order amounts in contracts and `Stocks` as available BTC collateral. The source uses those inputs in the same numeric cap. This test uses 1 BTC of hypothetical free collateral so the cap leaves the one-contract default untouched.

The first full one-second poll of the inherited July 1, 2026 window sees the 58,572.9 USD ask. The source sends a 58,573.0 USD buy limit. In the zero-delay quote control the displayed size covers one contract. A fill at the ask would make the source's take-profit price 58,690.0458 USD. That price and the targets at the other modeled marketable arrivals fall between 0.1 USD price ticks. The source never calls `SetPrecision`. On a 0.1 USD entry grid, its 0.2 percent multiplier yields an on-grid target only for entry prices divisible by 50 USD. The dated connector's price conversion, active price band and attributable fill lifecycle remain open. The source throws after ten missing cover IDs and its exit hook only cancels pending orders.

Run the verifier offline with the staged Round 132 OKX quote and trade archives, the pinned [FMZ Markdown](https://github.com/fmzquant/strategies/blob/7853bb2bf262c4567ac238d3552d97f0e50cb801/%E6%9C%9F%E8%B4%A7%E5%8F%8D%E6%89%8B%E5%8A%A0%E5%80%8D%E7%AE%97%E6%B3%95.md) and the existing publisher-default proof.

```powershell
python -B verify_weekly.py '<Round 132 OKX market scratch folder>' '<pinned 4762.md>' '<repository research>/fmz-round38-4762-evidence.json'
```

The report preserves the quote receipts and opening arithmetic. It contains no order submissions, fills or scored rows.
