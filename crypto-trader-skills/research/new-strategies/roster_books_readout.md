# Five eligible Delta demo perpetuals at the owner pause

**At 15:33 UTC, omitting BTC restored four fresh, three-contract-deep books that satisfied the spread and protective-mark tests. Even those four offered less projected movement than their costs.** Neither the fixed BTC/ETH/SOL/XRP roster nor the flexible roster qualified for entry.

| Three contracts per asset | Projected room after stressed costs | Planned combined risk | Margin including buffer |
|---|---:|---:|---:|
| BTC, ETH, SOL, XRP | −$1.824 | $7.26 | $84.16 |
| DOGE, ETH, SOL, XRP | −$0.300 | $5.44 | $54.94 |

The public India testnet catalogue returned all 17 perpetuals. BTC, ETH, SOL, XRP and DOGE matched the nine authorized underlying assets. BNB, TRX, USDT and USDC had no eligible USD-settled linear perpetual in this snapshot. Three contracts represented 0.003 BTC, 0.03 ETH, 3 SOL, 3 XRP or 300 DOGE. [Delta product catalogue](https://cdn-ind.testnet.deltaex.org/v2/products?page_size=100&contract_types=perpetual_futures)

All five symbols passed depth and conservative three-second freshness checks at the 15:31 anchor, the 15:32:50 decision and the 15:33 entry clock. Each had a positive midpoint change over the preceding 110 seconds, but each had negative projected movement after charging the observed spread and a stressed 26.7 basis points in fees and additional execution costs. BTC showed a 72.05-basis-point decision spread and a mark outside the proposed bracket. DOGE, ETH, SOL and XRP passed the 30-basis-point spread and mark tests. The direction and selection records were sealed more than eight local-clock seconds before entry and were independently checked against the two-provider UTC bounds. [Baseline rules](roster_books_protocol.md) · [Additional IOC checks](roster_books_ioc_protocol.md)

**The owner paused at 15:40:56 UTC.** The collector and its helper processes terminated before the 15:43 first deadline, which also served as the second window’s anchor. The 15:45 decision/entry and the 15:55 deadline are missing. There are zero complete ten-minute comparisons and zero orders. Win rate, hypothetical ten-minute net return and realized P&L are unavailable. The registrations are closed at this partial checkpoint.

The portable evidence contains 43,190 public book, mark and control records from 44,301 complete raw records. It includes pre-entry witnesses, original chunk hashes and the last unsealed recording segment's hash. The verifier independently checked clock bounds, depth, all five direction and room calculations, all five four-coin combinations, risk figures, signed witness timing and the IOC exclusions. Run `python -B roster_books_pause.py` in this directory. The full-window replay requires both original deadlines and cannot be used on this partial capture. The SHA-256 of the portable evidence is `9fa4ff2116ce5fabb3433f140f203dcb9100e0158bd9f969609a7b8ed54be62e`. [Partial evidence](roster_books_pause.json.gz) · [Verifier](roster_books_pause.py)
