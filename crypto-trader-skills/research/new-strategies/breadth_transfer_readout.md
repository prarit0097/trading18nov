# November transfer of the three-versus-one rule

Across **1,440** scheduled decisions, one passed. The sole signal was short on November 14, 2026 at 22:20 UTC. SOLUSD was the largest three-contract leg by dollar notional. The lagged projected SOL catch-up was $0.99289 against a forecast four-leg round-trip cost of $0.81233. At the ten-minute endpoint SOL had moved down as predicted. The four-coin production basket still lost $0.02760 gross and **$0.83953 net** after $0.53824 in modeled fees and $0.27368 in execution drag. Increasing both costs by 50% gave −$1.24549. The reverse and always-long controls coincided and lost $0.78433 each. The sequential modeled portfolio had one loss and $0.83953 maximum drawdown.

| Decisions | Nov 11–20, 2026 | Nov 22–Dec 1, 2026 |
|---|---:|---:|
| Scheduled clocks | 720 | 720 |
| Three peers and largest leg failed the disagreement rule | 689 | 681 |
| Disagreement found, projected catch-up did not exceed costs | 30 | 34 |
| Insufficient feature-bar volume | 0 | 5 |
| Signals | 1 | 0 |
| Modeled production wins / completed baskets | 0 / 1 | 0 / 0 |
| Completed demo baskets | 0 | 0 |

The demo SOLUSD entry candle recorded zero contracts. The three-contract entry failed, so the demo has no executed trade, P&L or win rate. Its independent mark-to-mark reference moved by −$0.97185 after modeled costs. On production the four-leg mark reference was −$0.93688; the volume-supported traded-open endpoint was −$0.83953. Both are public historical models. The entry-minute aggregate volume used to support a modeled open was observable only after that minute. The period with zero offers has no sample win rate.

The transfer does not support promoting this rule. The single opportunity cannot estimate future win probability; the November windows had also been used for other research. The rule, timing and cost threshold were held fixed. No orders were submitted.

An independent exact-ratio implementation checked all 1,440 classification decisions. It matched 17,280 feature candles to 88 original five-minute production responses, checked eight original production minute responses and validated the imported rows against the 22 archived demo inputs. An independent bracket and risk simulation matched each venue's candidate, both controls, chronological outcomes, drawdown and ten-minute traded endpoints. Portable replay uses `python -B breadth_transfer.py` and `python -B breadth_transfer_checks.py --portable`; omit `--portable` to validate the original local response caches and archived demo sources. [Registered transfer](breadth_transfer_protocol.md) · [Compressed results](breadth_transfer_results.json.gz)
