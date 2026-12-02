# R8 passive entry and profit exit

The four-coin research rule entered zero historical baskets. The November archive lacked individual trades. On the December pre-registration tape, BTC's exchange quote missed the three-second age limit at one required endpoint of each decision. No historical win rate or net return per filled basket can be estimated.

| Historical UTC decision on 2 December | BTC quote that exceeded three seconds | Age by exchange clock |
| --- | --- | ---: |
| 19:30 | Current | 3.994 s |
| 19:45 | One minute earlier | 3.499 s |
| 20:00 | Current | 5.010 s |

ETH, SOL and XRP had eligible quotes at both endpoints of all three historical decisions. Across 23 November archive chunks, the inventory found 65,885 book updates, 32,954 marks, 34,064 candles and zero individual trade prints. Passive entry and exit depend on the aggressor's side, trade price and size, which those archived candles cannot supply. [Archive inventory](round8-old-archive.json)

The first preregistered forward decision, 20:15 UTC, also produced zero baskets. The last BTC and ETH top-of-book messages had arrived just 53 ms and 60 ms earlier, but the underlying venue books were 3.504 s and 6.481 s old. SOL and XRP met both endpoint requirements. An independent pass over the sealed raw rows reproduced the venue ages. Across the three historical and first forward clock there were zero submissions, fill proxies, timed liquidations, or realized trades. The win rate and average trade P&L are undefined. [Forward evidence](round8-results.json)

**The second prospective clock produced one unresolved entry proposal.** At 20:30 UTC the one-minute midpoint moves were −7.150 bp ETH, −4.726 bp BTC, −4.142 bp SOL and 0.000 bp XRP. All four quotes passed the illustrative budget and 250 ms activation check. The model posted BTC and ETH bids at $59,742.50 and $1,677.10, with SOL and XRP offers at $73.616 and $0.9425, three contracts each. At 20:30:02 UTC ETH's book first failed the freshness/continuity check. By then the tape had demonstrated zero entry contracts by strict trade-through. What happened to the modeled resting quotes afterward is unknown. The original capture ended 194.418 seconds after that decision, before a potential ten-minute exit. The successor recording has a different connection. Across both forward clocks there was one proposal, one unresolved entry, zero settled baskets, and zero Delta account orders. No base or stressed P&L can be assigned. [Final first-archive results](round8-results.json)

The frozen rule attempts three contracts per symbol and ranks four recent midpoint changes, buying two laggards and selling two leaders when dispersion is at least 5 bp. A passive entry or profit exit needs a sufficiently large opposing trade strictly through the posted price. Resting queue position, actual order arrival and exchange acknowledgments are unobserved. A 250 ms delay, fee model and crossing costs quantify assumptions. The 1% stop uses the liquidation-side quote on a one-second grid and may miss within-second excursions. The shared ten-minute liquidation uses the exact earliest fill plus 600 seconds. [Frozen protocol](r8-protocol.md) · [Replay](r8_replay.py)

Delta identifies buyer maker/taker role and provides separate trade occurrence, publication and top-book update timestamps. A recently received quote can therefore have an old exchange timestamp. The published maximum update interval for unchanged L1 data is five seconds, longer than this research rule's three-second freshness limit. [Delta public feed specification](https://docs.delta.exchange/#websocket-feed)

The offline checks exercised wrong-side and at-touch prints, late order activation, partial entry cancellation and taker cleanup, two partial profit-exit paths, the first-fill shared deadline, unobservable exits, protective stops and budget vetoes. [Checks](r8_checks.py) · [Sealed run results](round8-results.json)

## Successor recording at 20:45 UTC

The registered account remained blocked by its unresolved 20:30 proposal. The first successor message was received at 20:33:20.220 UTC, 5.802 seconds after the predecessor's last message. The new recorder reused connection number 1 in a separate run. Its observations cannot determine whether any predecessor quotes filled or remained open.

A separately initialized flat diagnostic also had no 20:45 entry. BTC's latest book arrived 79 ms before the decision, but its exchange timestamp was 4.644282 seconds old, over the frozen three-second maximum. BTC passed at the earlier endpoint. ETH, SOL and XRP passed at both endpoints. The independent raw-data audit agreed with the frozen replay for every symbol, so no model returns or win rate arise from this slot.

Four sealed successor chunks contained 41,858 observations through 20:49:59.913 UTC, including 39,772 book updates and 93 trades. Compressed and expanded hashes, declared row counts and the local observation sequence all matched. The original protocol, replay and product metadata fingerprints matched the predecessor result. The recorder's sequence establishes local file completeness within this segment. The public exchange feed provides no proof of every venue-side event. [Successor evidence](round8-successor.json) · [Independent audit](r8_successor.py) · [Audit checks](r8_successor_checks.py)
