# Remaining strategy backtests, round 79

One strategy gained a scored historical scope. Three pending cases gained independently verified evidence. Of the original 785 cases, **416 have tested scopes, 303 have documented exclusions and 66 remain pending**. The original workbook now includes 5,768 tested catalogue entries.

## Tested scope

- **#5996, Hummingbot perpetual market making.** The 0.10% bid and 0.20% ask configuration closed 1 ETH. Thirteen signed prints supported the modeled maker entry. The reduce-only take-profit limit crossed the independently checked bid, so the model charged a taker exit fee. Gross P&L was **+0.13 USDT**, fees were **1.588169 USDT** and net P&L was **−1.458169 USDT**. Closed drawdown was 1.458169 USDT. The original 1% and 2% spread fixture had no observed order interaction on the sampled day. [Evidence and reproduction](round79-pmm5996/reproduce5996.md)

## Pending scopes

- **#5983, Hummingbot PMM V1.** The original 1% spread and one-base-unit size were tested on both February 1 spot archives. Forty-one independently corroborated prints support a modeled **1 ETH maker buy**, with **2.36667 USDT** in modeled fee equivalent. The native 60-second cooldown was verified. The ETH inventory remained open at the end and BTC had no fills. [Evidence and reproduction](round79-pmm5983/README.md)
- **#5092, FMZ OKCoin BTC/CNY.** The original Groovy client asks for two depth levels and the strategy reads a third. Its startup fails in the verified exact two-level fixture. The annotated FMZ port separately takes at least 10.28 seconds per balanced polling cycle. Historical paired books, financing and fills remain missing. [Evidence and reproduction](round79-okcoin5092/README.md)
- **#6175, Luxor Bitcoin hashprice hedge.** The 122 official daily fixings reproduce the issuer's **0.06362368 BTC** expired gain and **0.01142208 BTC** cashflow drawdown for one short. Delivery obligations and actual fees remain unresolved, so the non-deliverable contract and net result stay pending. [Evidence and reproduction](round79-luxor6175/README.md)

## Verification

The [coverage audit](remaining-backtest-round79-coverage.json) accounts for all 67 cases pending at the start of the round. The two scored ETH legs and each pending diagnostic were independently checked. The repository suite passed 342 tests and 89 subtests. Both Delta Demo entry holds were present.
