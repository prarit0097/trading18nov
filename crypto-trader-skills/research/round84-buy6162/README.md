# Bybit BTC Buy Low #6162 dated offers and payoff evidence

The Wayback capture of Bybit's official page predates the June 18, 2026 expiry. It contains 15 alternative BTC Buy Low quotes for one expiration. Public spot prints and index candles determine the modeled settlement branch for 13 quotes and leave two sensitive to the exact reference price. Bybit's 100 USDT example at a 64,791.30 strike and 644.63% displayed rate computes to 0.00155250 BTC. The archived page's displayed index is above contemporaneous public highs, which prevents certifying offer freshness.

The report checks public market inputs across first-party endpoints and distinguishes the pictured preview from an accepted order. The original applied rate, exact settlement reference, credit and fees remain unverified. [Evidence and input receipts](nonpine-round84-bybit-buy-low-6162.json)

Keep the archived pages and raw exchange inputs in a scratch directory. Use `collect_6162_r84.py`, `retrieve_mementos6162.py`, `faq_6162_assets.py`, and `fetch_market_6162_r84.py` to prepare the evidence layout. Run `python build_6162_r84.py` to verify the receipts, compute payoff cases, and regenerate the report.
