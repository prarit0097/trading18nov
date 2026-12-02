# Round 7 — a cost-aware state model for four-coin baskets

**The frozen policy failed both full chronological tests.** August had one settled basket, a $22.25 loss. October had 691 proposals and none passed pretrade planning. The nine-day November 23–December 1 replication produced two winners among four settled baskets and −$1.46 net. One unresolved XRP exit on November 23 suspended the simulated account for the remainder of that block. Its four closes therefore describe the opening day alone.

| UTC block in 2026 | Eligible clock slots | Observable states | Action proposals | Settled baskets | Wins | Gross USD | Fees USD | Execution drag USD | Base net USD | Stressed net USD |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| August 1–15 | 1,080 | 454 | 357 | 1 | 0 | −21.3780 | 0.5804 | 0.2951 | −22.2535 | −22.6912 |
| October 16–30 | 1,080 | 841 | 691 | 0 | — | — | — | — | — | — |
| November 23–December 1 | 648 | 447 | 337 | 4 | 2 | +1.7499 | 2.1295 | 1.0828 | −1.4624 | −3.0686 |

The August SOL leg entered at $84.116 and gapped through its stop to a modeled $76.993 exit. Its gross loss was $21.369. This illustrates why a $10 planned-loss ceiling cannot guarantee the realized loss of a three-contract leg. In the recent block one trade-print requirement failed at entry twice, once each on two separate basket proposals. No partial basket entered the settled account. Following the unresolved exit, 330 further proposals were recorded while the account was suspended. [Test results and unresolved paths](round7-results.json)

## What the training data taught the model

The test used one fitted policy, trained on the May, June and July 1–15 Delta trade and mark archives. Eight states combined market direction, relative altcoin direction and unusual trade-to-mark premiums. Each state could select all long, all short, long the two majors versus short the two altcoins, the reverse, or no trade. The model used whole-day weighting and five days of shrinkage toward each action's pooled training result. It preferred the highest estimated base-net win probability among actions with positive shrunk stressed expectancy. [Registered thresholds and splits](round7-protocol.md)

There were 3,720 settled counterfactual action labels, with 60 from May, 2,064 from June and 1,596 from July. Several labels can represent different actions applied to the same market opportunity. The fitted policy chose all long in five states and stayed flat in the other three. Its selected training-state win estimates ranged from 25.9% to 44.0%. The fitted artifact hash was `43c7fa772fc45461ff8f1a72c60c94ba1599c05073fe91aabda8507fa6f65d87` before test collection. The deployment simulation applied the original cash, margin, four-contract-market and loss limits to each subsequent decision. [Frozen estimates and training coverage](round7-frozen.json)

**A handful of deadline prices distorted the estimated payoff.** The all-long training action had 929 labels on 34 dates. Its day-weighted mean stressed return was +54.51 bp while its median label was −25.32 bp. Five labels exceeded +200 bp after stress. The largest, +4,801.74 bp on the basket, came from a July 12 12:05 UTC entry whose SOL price moved from $76.77 to a $153.8839 deadline open. Under the shared five-minute engine, the opening price at the deadline closes the position if neither of the two preceding candles triggered its bracket. A price jump first appearing in the deadline candle can therefore produce an exit well beyond the nominal target. A live protective order and timed close could execute in a different order.

As a diagnostic after the test, clipping only positive training labels above +200 bp reduced the day-weighted all-long stressed mean to **−5.81 bp**. This sensitivity did not select another model, alter any reported trade, or change the registered gate. The archive supports a finding about sensitivity to rare testnet prints. It does not establish that those payouts were obtainable at size. [Independent tail and settlement checks](round7-verification.json)

## Probability and verification

The Brier score measures squared error between a preassigned win probability and the actual binary result. Lower is better. In August the state estimate scored 0.1200 versus 0.1145 for the pooled same-action training estimate. In the recent block it scored 0.2924 versus 0.2761. October has no score. Neither comparison favors the state probabilities, and five settled observations across the experiment cannot establish calibration.

The raw eight-series test archive has SHA-256 `27e3d6bbd6a06087410c0985c9acb67c865028d44978a61b90ca427d374e856d`. Independent decimal checks reconstructed all five settled baskets and 20 legs, verified their pre-entry states and selected sides, and reproduced costs, stressed P&L, settled-equity drawdown and Brier scores. The dates are outside the model's training set but overlap other project research, including four-READY collection dates. The recent nine-day block cannot meet the ten-active-date requirement. No private exchange endpoints were called. [Full public test archive](round7-delta.json.gz) · [Verification program](round7_verify.py)

Run from this directory with a writable path for rechecks. The retained full input is sufficient for both test scoring and verification.

```powershell
python -B round7_model.py
python -B round7_replay.py train delta-round2.json.gz F:/codex-temp/round7-model-recheck.json
python -B round7_replay.py score F:/codex-temp/round7-model-recheck.json round7-delta.json.gz F:/codex-temp/round7-results-recheck.json
python -B round7_verify.py delta-round2.json.gz round7-delta.json.gz F:/codex-temp/round7-model-recheck.json F:/codex-temp/round7-results-recheck.json F:/codex-temp/round7-verification-recheck.json
```
