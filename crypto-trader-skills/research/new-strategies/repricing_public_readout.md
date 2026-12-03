# Does the March entry-price veto transfer to the public India market?

**The same fractional forecast admitted all 139 classifiable four-coin entries.** With only its price anchor changed from the testnet close to the contemporaneous Delta India production close, the veto rejected nothing. Its simulated sequential account exactly matched the no-veto baseline. The alternative that carried the literal testnet target prices across venues rejected 84 entries; its own account settled 13 baskets, won one, and lost **$9.58** after costs. Neither version advances to account testing. This retrospective comparison used public candles on 14 dates. [Frozen comparison](repricing_public_protocol.md) · [Results and event records](repricing_public_results.json.gz)

### What the entry classifications predicted

| Model and classification | Original signals | Fully priced | Net wins | Gross USD | Fees | Execution drag | Net USD | Net at 1.5× costs |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Literal testnet price target, retained | 55 | 54 | 4 | +10.22 | 34.21 | 17.39 | −41.39 | −67.19 |
| Literal testnet price target, rejected | 84 | 81 | 5 | +5.02 | 51.71 | 26.29 | −72.99 | −111.99 |
| Fractional forecast at production close, retained | 139 | 135 | 9 | +15.23 | 85.92 | 43.69 | −114.38 | −179.18 |
| Fractional forecast at production close, rejected | 0 | 0 | — | — | — | — | — | — |

Both arms retained 55 of 139 classifiable clocks and disagreed on the other 84. They never both vetoed a clock. The 54 priced consensus-retained baskets lost $41.39 and 81 priced disagreements lost $72.99. In March 16–23 the literal arm retained 2/23 winners and rejected 3/41; in March 24–31 it retained 2/31 and rejected 2/40. Under the fractional arm the two periods had 5/64 and 4/71 winners. A four-coin entry could not be classified at one clock. Four other clocks had insufficient exit evidence, three involving XRP and one SOL. Win counts are after-cost/model-priced baskets. [Per-period results](repricing_public_results.json.gz)

### Sequential accounts with cash, margin and daily risk

| Arm | Net wins / known settlements | Known gross | Fees | Drag | Known net | Stressed known net | Drawdown of recorded closes | Full net |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| No veto | 2/11 | +5.09 | 6.95 | 3.53 | −5.39 | −10.63 | 7.56 | Unknown |
| Literal | 1/13 | +2.52 | 8.02 | 4.08 | −9.58 | −15.62 | 10.93 | −9.58 |
| Fractional | 2/11 | +5.09 | 6.95 | 3.53 | −5.39 | −10.63 | 7.56 | Unknown |

Each arm started with $136.80, carried settled cash and IST daily loss through both March partitions and enforced the original $10 per-leg/$30 daily reserve. The baseline and fractional accounts suspended after one unresolved exit. The literal account never admitted that unknown exit, remained observable, and lost money in each period. Its original, independent daily risk and capital checks vetoed 100 of 140 plans. As a separate fixed-cash comparison the literal rule won 1/25 priced standalone opportunities versus 3/57 in the baseline and fractional arms. Different sequential admissions prevent a matched complete-account claim for the literal arm against the other two. [Separate account histories](repricing_public_results.json.gz)

### Source of the cross-venue difference

The median absolute distance between the venues' immediately preceding trade closes was 1.04 bp for BTC, 2.01 bp for ETH, 241.42 bp for SOL and 37.16 bp for XRP. At one XRP timestamp the captured testnet reference was $0.0001 and the production reference was $1.4491. The literal target therefore carries the original venue's price discrepancies into the new veto. Applying the original forecast ratio to the production reference removes that discrepancy. [Public market inputs](repricing_public_candles.json.gz) · [Original testnet residual capture](residual_newdays_capture.json.gz)

As a separate, post-specified matched-label diagnostic, hold the original **testnet classifications** fixed while changing only the venue used to price the outcomes. Among the original 24 retained proposals, production prices yielded **2/24 winners, −$19.88**. Among the original 22 rejected proposals, production prices yielded **2/21 winners, −$14.33**. Restricting to the exact clocks with an observable trade outcome on both venues gives **1/5 winners, −$4.19** in the retained group and **1/8, −$4.15** in the rejected group at production prices. The original testnet figures for those same clocks were 4/5 and 0/8. This is the direct test of whether the previously reported split transfers to contemporaneous prices; the production data did not reproduce it. [Original classifications](repricing_transfer_results.json) · [Matched-label diagnostic](repricing_public_results.json.gz)

Each leg used three equivalent contracts with the original 5.9 bp fee and 3 bp execution allowance per side. Public production contract sizes matched the campaign sizes for all four instruments. Current production BTC tick size was $0.50 versus the original $0.10. A separately frozen current-tick sensitivity produced the same account net and settlements. Actual historical fee tier, March product settings and historical bid/ask depth at the signal instants were unverified. Delta documents historical candles, current REST depth and live depth streams. No timestamp-matched archived production books were available in this study. A candle's volume does not prove that three contracts stood at the quoted open. No private production account was accessed and no order was submitted. [Tick sensitivity](repricing_public_tick_note.md) · [Official market-data documentation](https://docs.delta.exchange/)

Run `python -B repricing_public_check.py` for the offline audit. The independently reconstructed forecasts, 280 veto decisions, 420 chronological account decisions, 420 market endpoints and 1,656 priced component legs reconciled. The portable input contains 57,784 minute records selected from 112 public date/series responses, with source URLs and digests. [Verifier](repricing_public_check.py) · [Capture](repricing_public_capture.py)
