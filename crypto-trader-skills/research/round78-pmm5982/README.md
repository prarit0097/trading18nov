# Hummingbot #5982 PMMister

The published default budget fails the venue's spot order minimum after rounding. The bounded 200 USDT configuration passed order checks and closed one matched BTC maker cycle before its original 120-second position-hold deadline. The residual BTC balance is separate. ETH reached the position-hold branch with no closed return.

Stage the three scripts in `round78/pmm5982` and follow the report's pinned prerequisites, archives and commands. The report includes separate exact replay and independent Binance verification hashes. [Detailed evidence](../nonpine-round78-hummingbot-pmmister-5982.json)
