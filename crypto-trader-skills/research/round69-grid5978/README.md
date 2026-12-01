# Hummingbot #5978 Grid Strike historical replay

The verifier executes the pinned Grid Strike, GridExecutor and PositionExecutor logic with archived Binance spot ETH quotes and trades. It checks each modeled resting order fill against the corresponding official signed trade and computes gross and fee-inclusive P&L, wins and drawdown independently of the native controller. [Detailed report](../nonpine-round69-hummingbot-grid-strike-5978.json)

Copy both scripts and the detailed report into a scratch working folder. With Python 3.13.5 and Pydantic 2.12.5 available, run `python stage_grid5978.py inputs` followed by `python verify_grid5978.py --inputs inputs`. Staging verifies the archived input hashes from the report. Verification compares the regenerated result byte for byte and prints both the 250 ms and 1 second acknowledgment scenarios.
