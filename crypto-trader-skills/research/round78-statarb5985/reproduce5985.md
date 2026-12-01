# Hummingbot stat_arb #5985 reproduction

The score covers one isolated Binance USD-M BTC-USDT and ETH-USDT maker cohort on September 1, 2026. Both orders open within the same controller proposal. Both executors close via maker take-profit, with all four position-side buckets flat at 13:45:39 UTC. The replay uses the original Hummingbot Python controller and position-executor source from the commit in the report. The exchange, scheduler, fills and account state are simulated from public data.

## Inputs

Keep the scratch layout `round78/statarb5985`, `round78/pmm5982` and `round71/statarb5985`. The Round 71 directory supplies the original pinned files, AST host, dated public constraints and November 1 comparison tape. `../pmm5982/replay5982.py` supplies the small offline tracked-order and lifecycle-state classes. Reuse the previously pinned input at `../../round71/statarb5985/binance-futures-rules-20261031.json`. The tested September account permissions and venue minima are unknown. The actual tested filter fixture is the published October 31 snapshot.

Download the six official September Binance ZIPs and their `.CHECKSUM` companions using `archive_inputs` in the report. The two full-day public quote files and two full-day signed-print files also follow the URLs and hashes listed there. Keep all of these file names as reported. The market data have no account identifiers. Package this note, the three verification scripts and the small report and workbook JSON for the shared checkpoint. The large archive files and the generated slice cache can be retrieved or rebuilt from the listed URLs and do not need to travel with the report.

## Offline check

From `round78/statarb5985`, use Python 3.13 with pandas 2.2.3, Pydantic 2.12.5 and scikit-learn 1.7.0. Keep dependencies and upstream source outside the scored market inputs.

```powershell
py -3.13 screen5985.py
py -3.13 screen5985.py 2026-09-01
py -3.13 replay5985.py source-action5985.json 1
py -3.13 replay5985.py bar-action5985.json 60
py -3.13 replay5985.py bar-action5985-repeat.json 60
py -3.13 verify5985.py
```

The candidate screen runs on each tapes' own local receipt clock. The 30-second refresh and 120-second hold were fixed before screening September. The 60-second Hummingbot controller API launch clock was set before running that alternate, after the one-second candidate replay exposed repeated proposals. It aligns with the published one-minute feature input. The PositionExecutor cadence stays at one second with a modeled 250 ms order receipt. Both timing alternatives are shown in the report, including the candidates with unresolved positions, a stale feed snapshot and the exact selected time. This is a within-sample compatibility test of an isolated cycle. The broader portfolio, exact latest and published default configuration, and out-of-sample results remain unmeasured.

The verifier independently checks that all seven partial fills match Binance archive trade IDs, signed side, prices, receipt timestamps and printed size. It confirms zero funding in the actual interval for each leg, reconciles both position sides and computes fee-inclusive P&L with decimal arithmetic. The reported zero drawdown is for the one-point closed-equity series. The original HEDGE hold-to-OrderExecutor reconciliation discrepancy remains outside the verified maker-only result.

Preserve the original `screen5985.json` for a byte-for-byte match to the sealed report. The current screen command also adds `day` and `data_receipts` metadata to a rebuilt November receipt. Those metadata alter its hash while leaving the November counts and candidate selection unchanged.
