# Bybit ETH Sell High predecessor #6163

This check separates a September 27, 2021 participant report of ETH converted to USDT from verified contractual settlement. The contemporaneous Bybit support reply describes a Uniswap ETH/USDT price at 10:00 UTC. The January 19, 2022 archived FAQ describes a separate rule based on a 30-minute multi-exchange spot index. It also specifies a benchmark five minutes after order success and yield accrual beginning at purchase. The later Bybit-spot rule is documented separately.

Eight pre-cutoff Uniswap observations across the three dates match in Blockscout and dRPC. On September 27, the last 0.05% and 0.30% pool observations before 10:00 UTC were 3,084.5891 and 3,092.5632 USDT per WETH. Both events were 159 seconds old. The two nearby source prices differ by about 7.9742 USDT per WETH. The 1% pool supplied no swap inside the bounded September 27 search. The participant's publication date leaves the true product maturity uncertain.

The public statement gives an approximate 91 USDT outcome. A dated order and settled credit for the same ticket are still required to identify the principal, benchmark, effective APY, duration, expiry, applied pool or oracle, fees, and payout. The workbook companion provides Pending coverage with no scored trade.

The detail JSON pins raw capture hashes and publicly readable source URLs. Keep the raw captures local. The capture script retrieves the bounded Blockscout logs, matching dRPC event logs and Ethereum cutoff block headers after the three clock captures have been staged. The published report captures that URL set including public API query parameters. Factory capture calls use the Uniswap V3 factory contract at the documentation address, `getPool(WETH, USDT, fee)` at `latest` for the three enumerated tiers. WETH and USDT use 18 and 6 decimals respectively.

Run `python verify_bybit_sell_high6163_r84.py <capture-directory> <published-round78-evidence-json> --check`. Provider envelope bytes can change on re-download. The deterministic capture verification checks the exact archived bytes.
