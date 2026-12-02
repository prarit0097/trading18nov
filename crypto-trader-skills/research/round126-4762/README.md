# Strategy 4762 legacy 796 order admission

Disposition remains pending. The recovered exchange documents establish historical order-admission rules and introduce a source-specific index dependency. They do not supply attributable order acknowledgments, fills, a reversal, or a score.

The August 29, 2014 issuer rule puts the weekly BTC contract in the $500 to under $600 previous-settlement band. It describes allowed prices as bounded by the preceding hour's BraveNewCoin weighted-average benchmark plus or minus $60. The previous settlement was $507.40. Under the published symmetric limitation, the illustrative $509.21 buy would fit a benchmark in the inclusive $449.21–$569.21 interval. The benchmark around the order's relevant time remains unverified.

The issuer's March 16, 2015 rule and March 20 weekly diagram define a maximum price for new buys and a minimum price for new sells. For weekly futures, the venue applies the tighter of the futures lookback and the latest BraveNewCoin index. The futures reference uses the past 60–120 seconds, then 120–180 seconds if empty, then the last older trade. The rule covers new opens and closes, including venue-submitted stop or liquidation orders. Already-resting orders can still match outside the current limits. The archived coefficient help page has a heading and an empty body. The exact rule activation date predates or equals the March capture and remains unverified.

The issuer identifies a native BraveNewCoin history endpoint. Three recovered responses each contain 289 prices and one latest UTC timestamp. With the documented five-minute cadence, their inferred windows span 24 hours each, ending on January 12, February 17, and May 11, 2015. The candidate August 2014 and April 2015 quote times fall outside those windows. The available April 6 weekly signed tape ends 408 seconds before the candidate book capture, leaving both 2015 admissibility lookback windows outside its coverage. The April 6 public buy-page capture redirects to login.

The venue's own archived index table contains 20 display rows and nine distinct index observations. Its latest index value is $258.5020 at April 5, 2015 17:53:02 UTC, 9 hours 27 minutes 41 seconds before the candidate book. The source display's UTC+8 offset agrees with the raw epoch in each of the 20 rows.

The local dynamic-limit payload filename records the requested August 2014 archive date. The archive redirected to its March 16, 2015 capture. Verification checks the actual capture timestamp and the report records both URLs.

Run the verification offline against the retained payloads and the two pinned prior-round inputs. Pass the local research root as the only argument if the verifier is copied to a different directory. The fetch script records source URLs, final capture URLs, HTTP status, byte counts, and hashes.

```powershell
python verify_796_round126.py
```

