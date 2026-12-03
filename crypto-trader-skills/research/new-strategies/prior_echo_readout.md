# Did the #4828 winner also appear at the same time on production?

**Yes.** At 15:05 UTC on November 25, 2026, the previously identified four-coin short returned **+$4.62 on native demo and +$4.34 on production** in the protected historical model after stressed costs. The reverse direction lost $5.87 and $5.73 on those same two price series. Both venues exhibited the move. Its earlier lack of a compatible prior-close sell price in all four coins still matters for execution. [Prior sell-price test](printed_floor_readout.md)

All seven fully priceable demo baskets had measurable public production counterparts at exactly the same timestamps. Their stressed P&L signs matched in all seven cases: one winner and six losers. The venues share the market event. These are seven pairs, not fourteen independent observations.

| Same seven modeled baskets | Base net USD | Stressed net USD | Matched reverse, stressed USD |
|---|---:|---:|---:|
| Native demo | −7.4596 | −10.3083 | −3.4509 |
| Public production | −7.4211 | −10.2588 | −3.6102 |

**Could the prior minute identify the winner?** A predeclared filter required all four coins to show at least three contracts in each of the two previous minutes on both venues, and the last close-to-close basket move to cover stressed round-trip costs in the direction of the forecast on both venues. It admitted **0 of 73 signals**. Twelve were evaluable and fell short. The other 61 lacked the required evidence. This leaves the filter's own conditional win rate undefined. For the winning signal, production's prior move missed costs by **$1.72**. Native XRP reported zero contracts in the 15:03 candle and 68,401 in 15:04. That second observation could not establish a traded starting price a minute earlier.

| Original signal block, UTC 2026 | Source offers | Prior evidence insufficient | Confirmed | Observed and declined | Priced on native / production |
|---|---:|---:|---:|---:|---:|
| July 14–20 | 36 | 34 | 0 | 2 | 1 / 28 |
| Nov 25–Dec 1 | 17 | 15 | 0 | 2 | 3 / 16 |
| Transfer Aug 14–20 | 11 | 8 | 0 | 3 | 0 / 3 |
| Transfer Nov 14–20 | 9 | 4 | 0 | 5 | 3 / 8 |

The side for both venue price paths comes from the original native source strategy. Production did not generate an independent Pine signal. Prior candle prices and volume come from the original hashed full response bodies, including timestamps omitted from the older compact projections. Historic publication latency, executable depth, IOC prices and actual fills remain unknown. The result supports a shared price response at one timestamp and supplies no pre-entry selection edge. [Frozen analysis](prior_echo_protocol.md) · [Dated observations](prior_echo_data.json.gz) · [Portable and raw replay](prior_echo_replay.py) · [Independent verification](prior_echo_checks.py)
