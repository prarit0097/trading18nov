# Hummingbot #5985 Stat Arb sizing and native HEDGE reconciliation

Archived BTC and ETH futures data support admission and signed-trade-capacity checks for a fixed 78 USDT per-leg alternate. The unchanged HEDGE position accounting retains four reported holds when fed a matched two-leg close control. An otherwise identical ONEWAY control is flat. [Detailed replay and assumptions](../nonpine-round71-hummingbot-stat-arb-5985-hedge.json)

From this directory, run `python stage_r71_statarb5985.py <scratch-directory>` then `python verify_r71_statarb5985.py --inputs <scratch-directory>`. The runtime uses the [pinned Round 68 verifier](../round68-statarb5985/verify_statarb5985.py) and checks its byte hash. Environment versions and public market inputs are in the report. The diagnostic evaluates isolated entry windows and a native state-accounting fixture. Paired historical exits and performance metrics are unresolved.
