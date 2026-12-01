# Luxor #6175 Bitcoin hashprice hedge

The 122 BTC index observations reproduce the issuer's reported 0.06362368 BTC settled price-difference leg. Cashflow drawdown was 0.01142208 BTC. The recorded UI leaves any separate delivery obligations and fees unresolved, so the contractual net result remains unscored.

The [evidence report](luxor-settled-contract-6175-round79-evidence.json) lists the public source URLs, capture filenames and digests. Stage the inputs in a scratch folder with the report. Run `python verify_luxor_settled6175_r79.py <scratch>` to recompute the cashflow, drawdown and market cross-checks.
