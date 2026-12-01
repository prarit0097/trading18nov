# Luxor BTC hashprice forward #6175

The 122 settled UTC days reproduce the issuer's published +0.06362368 BTC price-difference leg on a 16 PH/s sale. The cumulative difference series has a 0.01142208 BTC peak-to-trough drawdown. The defensible result covers the price-difference leg. A complete cost-adjusted NDF lifecycle remains pending.

The December 22–31 dashboard combines 32 PH/s short and 5 PH/s long at the published strike. The combined price difference is 0.03031533 BTC, and the corresponding single 16 PH/s leg is 0.01796464 BTC. The December 31 amounts are 0.00324081 BTC combined and 0.00192048 BTC single. An aggregate payment cannot be treated as proof of a specific underlying contract's actual remittance.

Luxor documents the ordinary 18% BTC initial margin from April 2024. It gives a conditional 0.245952 BTC collateral requirement on 1.3664 BTC notional. The delivery class, effective margin receipt, trading charges, and account-level settlement remain unverified. The dated DTCC bulk path gave an archive-tier access error before any rows could be read.

Run `python verify_luxor6175_r84.py <round84-captures> <round79-captures> <round79-published-report> --check`. The evidence JSON binds source URLs, capture hashes, and the previously published report. The Round79 verifier independently uses the original rates and network controls. Keep raw capture files local.
