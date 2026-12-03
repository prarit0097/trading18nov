# Can a volume-supported transaction price improve four-coin execution?

**The entry-price check avoided six modeled losing baskets. The directional strategy still lost before fees and after fees.** Keep the check as a research finding and keep this strategy out of demo trading. The historical dates were used in other project studies. No account orders were placed. [Registered rule](account_edge_protocol.md) · [Historical results](account_edge_history.json)

The workbook's VWAP and volume-weighting strategies 1049, 3000 and 5503 lost after costs on BTC and ETH in both Binance catalogue periods. Their lesson here was to test execution price explicitly. Every 15 minutes within the registered hourly slots, the new rule estimates a coin's recent transaction-price reference using the volume-weighted median of positively traded Delta minute closes. It estimates that half the distance to that level closes within ten minutes, proposes buying below the reference or selling above, then recalculates the signed opportunity using the entry price. If the four-coin basket's remaining expected gain no longer covers 17.8 basis points in round-trip costs, it declines entry. The test fixed the estimator, one-half assumption, timing and costs before calculating strategy outcomes. A minute close with the entire minute's reported volume is an approximation to transaction-level weighting. [Catalogue records](../delta-pine-liquid-replay.json) · [Decision rule](account_edge_signal.py)

| Historical four-coin result | November 11–20 UTC | November 22–December 1 UTC |
|---|---:|---:|
| Scheduled clocks | 720 | 720 |
| Signals before repricing | 57 | 34 |
| Standalone baskets rejected by repricing | 5 | 1 |
| Counterfactual net on those rejections | −$11.6713 | −$6.3976 |
| Repriced standalone baskets modeled / net winners | 14 / 5 | 13 / 4 |
| Entered standalone baskets with unknown exit | 9 | 0 |
| Standalone modeled gross | −$4.5153 | −$6.5127 |
| Standalone fees / execution allowance | $8.0146 / $4.0752 | $6.8323 / $3.4740 |
| Standalone modeled net / stressed net | −$16.6052 / −$22.6501 | −$16.8190 / −$21.9722 |
| Standalone always-long net at the same priced clocks | −$0.1334 (14) | −$7.8518 (13) |
| Sequential account known closes / net / stressed net | 3 / −$2.0781 / −$3.5004 | 13 / −$16.8190 / −$21.9722 |
| Sequential account terminal P&L | Unknown | −$16.8190 |

Each standalone basket starts from the same illustrative cash to measure its individual feasibility. Across those 27 fully priced baskets the candidate won 9, gross was −$11.0280 and modeled net was −$33.4242. Adding the six rejected baskets back would give −$51.4931 on 33 known observations; nine unresolved exposures would still have unknown outcomes. All six rejected baskets happened to lose. The small retrospective sample does not establish that the check raises future win probability. Because the accepted trades already lost before trading costs, eliminating fees would not make this sample profitable. [Per-clock decisions and alternatives](account_edge_history.json)

For a sequential $136.80 research account the earlier block suspended after an entered basket lacked a positive-volume SOL deadline minute. Forty-eight later signals therefore remained unentered by that account. The later block completed all modeled exits, had seven active UTC dates, ended at $119.9810 and had a realized peak-to-trough drawdown of $17.7802. Both periods used exactly three contracts per coin, 5× maximum leverage, 80% margin allocation, fee-inclusive $10 leg and $30 IST-day risk gates, one-minute mark-triggered stops/targets and ten-minute deadlines. Historical entry and exit bars had to report at least three contracts; their total volume cannot prove that the entire quantity was available at the candle's opening price. [Account and standalone replay](account_edge_replay.py)

Across all 91 original signals the fee-adjusted mark endpoint was positive 32 times, with −$67.5336 combined. Always-long won 33 times and totaled −$47.3521. The mirror won 24 times and totaled −$83.0812. On four sealed native bid/ask recordings during December 2–3, 12 scheduled clocks were covered. Five had a complete entry book, six a complete deadline book and three had both. Eleven decisions lacked a positive-volume last feature minute across all coins and one failed the projected-cost check. This yields zero native-quote-priced trades. [Native book audit](account_edge_books.json)

An independent verifier recomputes all 1,440 signal or veto results and every matched endpoint from a portable extract of reported prices and volume. It checks repricing, chronology, minimum size, leg fees, execution costs and aggregate outcomes across 616 leg calculations including both controls and repeated account/standalone observations. Run `python -B account_edge_verify.py` beside the historical results and the extract. [Independent verifier](account_edge_verify.py) · [Portable public-market input](account_edge_evidence.json.gz)

At the blind December 3, 03:35 UTC clock, the decision was sealed 38.44 seconds before entry. Across three contracts per coin, the estimated gross move was **$0.03825 against $0.79408 of costs**. BTC, ETH, SOL and XRP respectively had 30, 24, 14 and five active minutes in the reference calculation. The rule declined entry, and the separately recorded entry book also failed the four-coin freshness/depth requirement. This adds one prospective decision and zero trades. [Registration](account_edge_registration.json) · [Forward decision](account_edge_forward_results.json) · [Original public receipts](account_edge_forward_evidence.json.gz)
