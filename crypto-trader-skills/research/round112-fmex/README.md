# FMEX strategy revisions and debt conversion

The September 2020 publisher archives preserve both 60-second price-band gates and their cleanup and shutdown paths. The archived default values are unavailable. The affiliated source mirrors preserve the later defaults. Neither strategy uses FUSD balance or cumulative mining credits as its stop trigger.

The issuer describes conversion of eligible contract equity at the March 1 market average. Its later credit notice applies that same conversion base to BTC credits and matched FUSD debits. Original numerical conversion, reconstructed book state and account postings are missing. This report adds no score. [Short strategy archive](https://web.archive.org/web/20200918100704id_/https://www.fmz.com/strategy/178417) · [Long strategy archive](https://web.archive.org/web/20200927140937id_/https://www.fmz.com/strategy/178347)

For reproduction, place the verifier and two manifests in scratch. Download the archived publisher pages as publisher2020-10.body and publisher2020-11.body. Save each manifest source under the corresponding strategy ID, hyphen, commit SHA and .body. Run the checker with --scratch and --archive-root. The latter contains the original Round 96 inputs and the existing Round 108 issuer captures. The evidence JSON includes the relevant issuer links and capture hashes.
