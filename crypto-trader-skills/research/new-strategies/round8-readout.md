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
