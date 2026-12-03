# July and August positioning replay at five-second resolution

**Zero of the 48 previously registered basket attempts had enough five-second data to calculate a four-coin P&L.** These were 36 July attempts on 31 distinct clocks and 12 August attempts on 10 distinct clocks. For all 41 clocks the Delta India testnet endpoint accepted both the BTCUSD and ETHUSD traded-candle requests. All **82 successful requests returned zero observations** from the opening five-second interval through the exact ten-minute deadline, inclusive. This establishes the coverage gap at these specific opportunities. [Captured exchange responses](positioning_5s_tape.json.gz) · [Attempt reconciliation](positioning_5s_results.json)

The service explicitly rejected the five-second mark symbol for each of BTC and ETH at one clock in each month. The error identified BTCUSD and ETHUSD as the two supported identifiers. The audit used the advertised traded symbols at all 41 clocks. Without an active trade entry, causal mark path and active exit, a cash P&L or win rate remains unknown. Deduplicating the source clocks preserves multiple strategy attempts on the same market event. [Public Delta testnet candle endpoint](https://cdn-ind.testnet.deltaex.org/v2/history/candles) · [Prior attempts and one-minute models](positioning_minute_results.json)

| Strategy | Registered attempts | One-minute mark-trigger baskets priced | One-minute known net USD | Five-second baskets priced | Matched P&L change |
|---|---:|---:|---:|---:|---|
| Position build | 14 | 8 | −8.09 | 0 | Unknown |
| Large-trader divergence | 28 | 9 | −5.72 | 0 | Unknown |
| Deleveraging reversal | 6 | 3 | −3.02 | 0 | Unknown |

**Positive control.** The same endpoint, interval, duration and symbols returned 121 BTC five-second candles and 120 ETH candles for November 23, 14:05–14:15 UTC. All 121 BTC intervals and 32 ETH intervals had positive volume. At 14:05:00 ETH had no five-second candle. At 14:15:00 ETH recorded $2,726.30 throughout the interval with reported volume of two contracts. This adds evidence about the unusually large modeled loss on that date in the separate volatility-band transfer experiment. The recorded opening five seconds provide no entry print, and the outlier deadline interval traded fewer than the strategy's three contracts in total. Its one-minute simulated net loss remains a conditional price sensitivity. [Original volatility-band analysis](family_transfer_readout.md) · [Control candle records](positioning_5s_results.json)

To reproduce the audit offline, run `python -B positioning_5s.py verify` in this directory. It checks all original market clocks and directions' parent records, both traded-symbol receipts for every clock, the four mark-symbol rejections, the later positive control and the null results per attempt. No strategy threshold or prior ledger changed, and the research submitted zero orders. [Reproduction](positioning_5s.py)
