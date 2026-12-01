# #6165 public OKX fixing corroboration

Run the offline verifier in the Round 84 scratch folder to compare the three frozen public option exercise-history payloads against the earlier matched OKX index candles and rebuild the report and coverage companion.

```powershell
py -3.13 verify6165.py
```

The `input-evidence6165.json` input exactly copies the [published Round 77 index archive](../round77-knockin6165/okx-btc-knockin-market-evidence-6165.json). The dated option history files hold the official OKX public payloads for all three hosts. The report records those request URLs, original response digests, and differences between the instruments. The endpoint uses a rolling historical window. Use the preserved response to repeat validation if the oldest dates become unavailable.

The workbook companion records a pending evidence finding and contains zero scored rows. The published option exercise index provides a corroborating market benchmark. The fixed-coupon order confirmation and credited coupon and principal fields remain necessary to settle an attributed note.
