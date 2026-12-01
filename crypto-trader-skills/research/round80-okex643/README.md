# FMZ #643 OKEx calendar hedge

The verified free sample contains nine instrument maturities with 24 hourly bars each. The original strategy requires 51 bars and uses the BSV account and contract multiplier keys. Controlled runtime tests reproduce a second-leg rejection and the resulting unhedged exposure. The venue's historical fee schedule also varies with account liquidation mode.

Stage the pinned FMZ source as `643.md`. Run `python collect_643_tardis.py <scratch>` to collect the public samples, `python verify_643_market.py <scratch>` to reconstruct the market coverage, and `node verify_643_runtime.cjs <scratch>` to check the strategy's original runtime logic. [Evidence and source references](../fmz-native-round79-643-calendar-market-clock.json)
