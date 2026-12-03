# Delta four-market UTC clock recurrence

**Reject this version for demo enrollment.** The candidate lost on all 16 fully priced baskets. On those same clocks an always-long comparison also lost overall, with a smaller modeled loss. Three further baskets had incomplete exit evidence. The 16 settlements describe a known subset; total strategy P&L across all opened baskets remains unknown. [Fixed protocol](next_regime_protocol.md) · [Results and individual legs](next_regime_results.json)

| 2026 UTC, days 1–15 | Four-market signals | Settled | Wins | Gross USD | Fees USD | Estimated execution cost USD | Net USD | Net at 1.5× costs USD | Settled drawdown USD | Unresolved |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| May | 4 | 0 | — | — | — | — | — | — | — | 0 |
| June | 55 | 4 | 0 | −4.56 | 2.09 | 1.06 | −7.70 | −9.28 | 7.70 | 1 |
| July | 13 | 5 | 0 | −0.30 | 2.83 | 1.44 | −4.57 | −6.71 | 4.57 | 1 |
| September | 18 | 0 | — | — | — | — | — | — | — | 0 |
| October | 0 | 0 | — | — | — | — | — | — | — | 0 |
| November | 12 | 7 | 0 | −4.32 | 4.07 | 2.07 | −10.46 | −13.53 | 10.46 | 1 |

There were 6,480 scheduled clocks. Of 102 signals, 27 failed planning, 16 settled, three encountered unknown exits, and 56 arrived after the simulated account had been suspended. All matched long comparisons settled for a cumulative −$14.20, against −$22.74 for the proposed directions (both across independent block accounts). The later November comparison lost $9.19 long and $10.46 using the proposed directions. Zero of three chronological comparison blocks passed. Zero demo orders were submitted.

**Why the rule failed.** As a separate diagnostic after the replay, all 102 signals had complete same-clock mark endpoints even when the replay could not enter. The ten-minute mark movement in the proposed directions would clear the modeled cost on 15/102 signals, versus 20/102 always long. On the 30 later signals the counts were 4/30 versus 6/30. Limited execution evidence and account constraints reduce opportunity, but relaxing them does not recover a consistent directional advantage here. These mark comparisons use neither fill evidence nor bracket exits. [All-signal endpoint comparison](next_regime_markouts.json)

The audit reconstructed directions using datasets truncated before every accepted decision and recomputed quantities, P&L, fees, drag, and holding and funding boundaries across 64 constituent legs. It reconciled all 16 matched settlements. Gaps, imperfect execution modeling, prior project use of these dates and static historical product specifications limit inference. The sources and file hashes are recorded in the results. [Verification](next_regime_checks.py)

Run these commands from this directory with the project Python environment.

```powershell
python -B next_regime.py
python -B next_regime_checks.py
python -B next_regime_markouts.py
```
