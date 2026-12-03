# Terminal losses hidden by the original closed-trade screen

Of 27 configurations positive under 1.5 times costs in both workbook windows, 25 carried open lots. Replaying their original engines and marking those lots at the **adverse extreme of the final traded bar of each segment** leaves **17 of 25 configurations positive in both windows**, representing **15 distinct strategy IDs**. Eight configurations lose their two-window status. The two previously flat configurations also remain positive, bringing the overall result to 19/27 configurations and 17/24 distinct IDs with at least one passing configuration.

The source-specific results overlap. The 25 open configurations cover 22 distinct strategies; IDs 2931, 5364 and 4785 each appear as pooled BTC+ETH and a constituent market. For 2931 the BTC-only row survives but the pooled row fails. Counting every configuration gives 145 open lots in Reference and 55 in Later. Counting each underlying strategy/market/segment only once gives **126 and 54**, respectively. The market samples otherwise share the same selection dates, and these are retrospective comparisons.

## Chronology, costs and uncertainty

The original periods run September 23–October 20 and October 21–November 3, 2026 inclusive in India time. September 23 00:00 IST is September 22 18:30 UTC. The next window begins October 20 18:30 UTC, and ends November 3 18:30 UTC. Delta trade gaps split the first window into two independent broker segments. Depending on the bar interval, the segment immediately before the October gap ends October 17 at 18:00 or 18:30 UTC. The final Delta segment and the later window may also end at 18:00 or 18:30 UTC. Each open lot is marked within its own segment. The Binance 15-minute test has continuous windows ending October 20 and November 3 at 18:30 UTC. Exact segment starts, terminal candles, signed quantities and entry timestamps are saved in the portable results.

All 26 Delta configurations are in USD. The remaining Binance ETHUSDT configuration is in USDT. The points in the table are original-size modeled P&L per window. No currency conversion or aggregation across strategies is used. Each subtotal includes closed gross less 1.5 times the original 5.9 bp fee and 3 bp execution allowance each way. For each open quantity *q*, the terminal contribution is *q* × (terminal price − entry price) less 13.35 bp × |*q*| × (entry price + terminal price). Adverse price means the final bar's low for longs and its high for shorts. The saved dataset also gives the mark at the final close. Every terminal candle carrying an open lot had positive observed volume. Candle volume does not establish that the whole position could have filled at its extreme. This sensitivity excludes actual queue position, liquidation, funding, or carrying the original lot across a missing-data gap. Original drawdown is closed-trade drawdown, not intrahold drawdown.

The original chart engine and broker, PineTS 0.13.1, ran all 22 unsettled source IDs with an added read-only observation of its native open-trade state. Original source digests were checked. Each underlying dataset and all queried Binance public ZIPs matched their original hashes. For each of the 50 formerly censored rows, closed counts, open counts, gross, fees, modeled execution cost, realized net and realized drawdown matched the workbook. The one Binance strategy requiring the isolated fine-literal compiler ran after Windows denied file access outside the scratch directory and TCP network access. The portable broker traces preserve the checksum and isolation receipt. A separate verifier reproduced the 200 terminal ledger entries, including constituent duplicates.

## Full configuration results

| ID | Market | Quote currency | Interval | Open lots in Reference / Later | Adverse P&L Reference | Adverse P&L Later | Both positive |
|---:|---|---|---:|---:|---:|---:|:---:|
| 466 | BTC + ETH | USD | 15m | 4 / 2 | 275.72 | -9.33 | No |
| 802 | BTC + ETH | USD | 15m | 4 / 2 | 916.94 | 584.99 | Yes |
| 1482 | BTC + ETH | USD | 15m | 0 / 0 | 219,149.72 | 28,466.38 | Yes |
| 1961 | BTC + ETH | USD | 15m | 5 / 2 | 20,721.09 | 11,761.11 | Yes |
| 2078 | BTC + ETH | USD | 15m | 1 / 2 | 126.14 | 233.27 | Yes |
| 2225 | BTC + ETH | USD | 15m | 20 / 9 | 592.21 | -22.03 | No |
| 2456 | BTC + ETH | USD | 30m | 3 / 1 | 890.50 | -3.53 | No |
| 2931 | BTC + ETH | USD | 15m | 30 / 15 | 4,456.27 | -336.52 | No |
| 2931 | BTCUSD | USD | 15m | 15 / 0 | 280.59 | 81.64 | Yes |
| 3750 | BTC + ETH | USD | 15m | 4 / 2 | 132.24 | -22.29 | No |
| 4102 | BTC + ETH | USD | 15m | 4 / 2 | 114.07 | -5.94 | No |
| 4122 | BTC + ETH | USD | 30m | 3 / 2 | 175.47 | 79.28 | Yes |
| 4181 | BTC + ETH | USD | 15m | 3 / 2 | 142.00 | 1,059.63 | Yes |
| 4267 | BTC + ETH | USD | 15m | 2 / 0 | -0.11 | 34.81 | No |
| 4530 | BTC + ETH | USD | 30m | 4 / 3 | 355.86 | 4.34 | Yes |
| 4623 | BTC + ETH | USD | 15m | 0 / 0 | 214.21 | 73.82 | Yes |
| 4785 | BTC + ETH | USD | 30m | 5 / 0 | 18,139.02 | 66,048.84 | Yes |
| 4785 | BTCUSD | USD | 30m | 2 / 0 | 14,610.17 | 66,325.48 | Yes |
| 4828 | BTC + ETH | USD | 15m | 4 / 2 | 73,525.73 | 4,451.26 | Yes |
| 4994 | BTC + ETH | USD | 30m | 4 / 2 | 499.80 | 1,762.92 | Yes |
| 5068 | BTC + ETH | USD | 60m | 4 / 2 | 28.03 | 50.66 | Yes |
| 5233 | ETHUSDT | USDT | 15m | 11 / 1 | 3,279.72 | 48.13 | Yes |
| 5364 | BTC + ETH | USD | 15m | 4 / 2 | 204.35 | 30.72 | Yes |
| 5364 | ETHUSD | USD | 15m | 2 / 1 | 502.10 | 58.48 | Yes |
| 5392 | BTC + ETH | USD | 15m | 2 / 0 | 114.38 | 873.46 | Yes |
| 5509 | BTCUSD | USD | 120m | 2 / 1 | -24.97 | -3.67 | No |
| 5710 | BTC + ETH | USD | 30m | 3 / 0 | 299.98 | 115.78 | Yes |

The first preregistration selected the lowest ID, 466. Its stressed closed-only profit was +$275.30 and +$22.77. With the adverse terminal valuation it became +$275.72 and −$9.33. The Later window fails, which disqualifies its planned transfer. Rule 802 was commissioned separately after screening, with its own registration and subsequent windows. [Rule 802 transfer report](openlot_802_readout.md)

[Original open-lot protocol](openlot_protocol.md) · [Original workbook screen](catalogue_pair_check.py) · [Source broker observations](openlot_traces.json.gz) · [All terminal valuation calculations](openlot_results.json.gz) · [Independent checks](openlot_checks.py)

### Reproduce the original broker observations

Install PineTS 0.13.1 with package lifecycle scripts disabled in a public scratch directory, alongside the local Python dependencies in site (TA-Lib) and the normal openpyxl/NumPy dependencies. Run openlot_replay.py to verify and re-execute the native Delta cohort. Use its --prepare-isolated option to build the Binance inputs. Then run openlot_isolate.py on Windows to confirm both operating-system restrictions before executing the extra source, and run openlot_pack.py and openlot_analysis.py. The independent checks use only the published packs and do not require rerunning third-party strategy code. The original native hashes and the npm package integrity are retained in openlot_traces.json.gz.
