# Operating one registered public quote session

The observer reads the public Delta India testnet product catalogue, its five-symbol order-book/mark socket, and two public clock providers. The default `show` example below only displays UTC enrollment times and the scratch location. Nothing is scheduled automatically. It cannot access an exchange account or send an order.

From this directory, use the run mode appropriate to the session.

```powershell
python -B multiday_quotes_observer.py show --session 1
python -B multiday_quotes_observer_checks.py
```

Session 1's intended socket window is **December 4, 2026 07:33:21–07:45:48 UTC**. Its phase-1 entry is 07:35:01 and phase-3 entry is 07:35:33. For an authorized future capture the coordinator checks live usage immediately beforehand, checks that no recorder is already enrolled for that session, and starts the following foreground command between 07:28:21 and 07:33:19 UTC, allowing time for the public product check. The same implementation works for any one of the eight pinned sessions. Use `show` for that session's own exact bounds. If an appropriate recorder already exists, avoid starting a second one; this implementation seals captures it owns and does not adopt arbitrary external files.

```powershell
python -B multiday_quotes_observer.py capture --session 1
python -B multiday_quotes_observer.py seal --session 1
python -B multiday_quotes_observer.py replay --session 1
```

The coordinator enforces the current campaign quota and owner pause. To stop an active observer, create the `STOP` file **inside its own session directory**; the child checks it every 250 milliseconds, and the parent waits for that child. Local process IDs are recorded in `processes.local.json`. The data directory for session 1 is `F:\Trade-research-scratch\multiday-quotes-dec2026\session-01`. For exact-once enrollment its `once.lock` survives process restarts. Do not remove it to recapture a session. A later session has its own independent lock and schedule.

A probe more than one second late, an incomplete subscription, an unsafe clock, a missing pre-entry witness or a missing post-clock wire watermark leaves that evidence missing. Stale exchange publications and budget violations retain their own measured vetoes where the available evidence proves failure. No missed clock moves to a later time. After an orderly stop, sealing preserves completed observations plus every unavailable arm or stage. After a crash or if enrollment was missed altogether, allow the registered deadline plus five seconds to pass, then run `seal`. It never starts a socket. A crash-truncated final wire line is excluded from replay, with full-file digest, retained-prefix digest and omitted byte count recorded. A normal terminal receipt requires an exact byte/record count. Reusing a portable filename with different content raises an error.

Each sealed folder contains `wire.jsonl.gz` (original complete wire bytes), `inputs.json.gz` (protocol and manifest pins, original catalogue, clock evidence, saved frame boundaries and pre-entry witnesses), and `summary.json`. The two compressed files can be copied into the corresponding session folder under the documented F scratch root and replayed together in an independent checkout. The compact summary identifies flexible and fixed rosters, each arm's first decisive stage, exact locked IOC caps, displayed prices and depth, modeled fees/drag where available, and matched-appearance success. Public terminal prices establish observable exit liquidity only, regardless of whether stops may have been crossed earlier. Account P&L is unavailable.

The separate [quote-retention experiment](multiday_quote_retention_protocol.md) reads those sealed files with `python -B multiday_quote_retention.py` or `--session 1` for one capture. Use this after sealing. It rechecks the original selected roster and signed caps at the preregistered one-second and four-second cuts. The command prints its comparison, opens no socket, and never alters a session file or the original readiness score. Missing or corrupt sealed archives retain both arms as missing. The same pre-entry probe is reused for at most four seconds with expanded drift bounds. Its results measure public quote retention before the original entry. They do not imply orders, fills or P&L.

Offline checks cover synthetic success, no feasible roster, old/missing quotes, a late witness, an attempted move beyond the frozen cap, opposite-side exit depth, interrupted wire tails, immutable output, CRLF/LF checkouts, and a replay of all 30 already observed December 3 selection clocks. None of these verification inputs count toward the eight newly registered primary arms. [Frozen schedule](multiday_quotes_schedule.csv) · [Decision criteria](multiday_quotes_protocol.md)
