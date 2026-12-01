# #6166 historical autocall branch verification

This Round 85 report applies documented OKX autocall branches to dated public fixtures. Two OKX domains supplied matching confirmed one-minute BTC/USDT index data for 91 observation windows. The listed BTC/USD option history supplies a separate cross-check. The calculations hold the published illustrative coupon and ratios fixed within each test case. They never treat an index mark as a paid OTC note.

Run the offline verifier in the preserved Round 85 scratch folder with Python 3.13.

```powershell
py -3.13 verify6166.py
```

The verifier reads okx-observation-inputs, the Round 68 source campaign image and the Round 84 benchmark report. Archive URLs and original SHA-256 values are embedded in the output. To re-fetch the observed official candle data, use collect6166.py. Keep the existing frozen data for verification when an endpoint's retention window moves.

The workbook companion keeps the entry pending and contains no scored P&L or settlement. A dated accepted note and associated coupon and principal credits remain required for actual settlement verification.
