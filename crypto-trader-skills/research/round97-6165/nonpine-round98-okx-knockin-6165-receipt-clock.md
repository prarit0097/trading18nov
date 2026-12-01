# OKX fixed coupon #6165 booking evidence and post-expiry sensitivity

OKX's October 22, 2026 Singapore announcement describes in-app live terms and subscriptions for eligible clients. It does not publish any completed note or credit. The broader OTC Master Terms distinguish an indicative term sheet from the issuer confirmation required to bind a negotiated order. One matching order must identify the investment amount and currency, strike, barrier, coupon, dates and observation method before any payout can be attributed. [Singapore launch](https://www.okx.com/en-sg/learn/singapore-structured-products), [Issuer Master Terms](https://www.okx.com/en-gb/help/structured-products-subscription-terms).

Two public OKX domains returned identical recent block-trade samples of 100 trades and 139 named options legs across BTC and ETH. The public leg fields identify listed instruments, side, size, price and trade ID. The bounded sample supplies evidence about listed hedges. It does not tie any block to a fixed coupon note or provide contractual coupons or account credits. [OKX public RFQ documentation](https://www.okx.com/docs-v5/en/#block-trading-rest-api-get-public-multi-leg-transactions-of-block-trades).

The previously examined illustrative note places its assumed expiry on November 21, 2026 with 100,000 USDT principal, an 81,000 strike and 63,000 knock-in barrier. The public BTC/USD listed fixing was 61,677.09 on November 20 and 58,004.27 at expiry. The public entry fixing was 80,707.22, below the absolute strike. Applying the separately illustrated 90% strike and 70% barrier ratios to the observed entry instead gives a 56,495.05 knock-in level. All 28 bounded observation prices remain above that level, so the relative illustration implies the cash-principal branch. Both calculations are illustrative market sensitivities with no accepted note. [Fixed coupon terms](https://www.okx.com/en-us/help/fixed-coupon-product-terms).

For the absolute-level illustration, 100,000 divided by 81,000 would deliver 1.23456790 BTC. Three OKX market domains agree on all 88 complete hourly BTC/USDT spot and BTC/USD index rows from the assumed expiry through November 24 UTC. The spot marks of 57,382.10–64,600.00 value the conditional BTC principal at 70,842.10–79,753.09 USDT. The implied simple coupon break-even ranges from 263.93% to 380.09% annualized before fees. The envelope counts Monday and Tuesday as business days after Saturday expiry. Actual credit could fall elsewhere, since the issuer's two-business-day target does not guarantee time of credit and the accepted order determines the contractual clock. An hourly extreme is a market mark. No hypothetical sale or observed cash receipt is entered. [Issuer settlement timing](https://www.okx.com/en-us/help/fixed-coupon-product-terms), [Historical candle API](https://www.okx.com/docs-v5/en/#rest-api-market-data-get-candlesticks-history).

## Reproduction

Use the frozen public BTC spot, index and RFQ JSON captures named in the market manifest alongside the verifier. It also reads the earlier Round 84 market-window proof from the parent research folder. `stage_fcn_market6165.py` can re-fetch public market history, though the rolling public block sample changes as new data arrives. Retain original response hashes when verifying the documented packet.

```powershell
python verify_receipt_clock6165.py --output independent-6165.json
```

Pending covers the missing matched acceptance, contract-level fixing, fees, and actual credited coupon and principal. The packet contains no scored result.
