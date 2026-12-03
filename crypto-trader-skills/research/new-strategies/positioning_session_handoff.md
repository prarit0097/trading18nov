# R6 London and New York demo admission handoff

**The running public observer cannot place an order.** It writes one immutable market observation per scheduled clock. The existing authenticated controller can enroll at most one cohort across all R6 windows, and only for the original `large_trader_divergence` rule. At the 04:43–04:46 UTC audit on December 3, one observer was running, both schedules and their seven source hashes matched, and neither upcoming session had a receipt. No private IOC controller was observed. The two legacy entry holds were in place, both study-specific holds were absent, and neither study showed a lifecycle or receipt database. The shared mutex file existed; only the controller's operating-system lease can establish exclusivity during an operation. These observations expire as account state changes.

### When a clock can qualify

| December 3 session | Registered clocks (UTC) | First clock eligible by time | Eligible by time alone | Pinned schedule SHA-256 |
|---|---|---|---:|---|
| London | 07:55–09:20, every 5 min | **08:05 UTC / 13:35 IST**, epoch `1796285100` | 13/18 | `9d07c40152aff8a96b2b6e7d1732fefe1f0f4b40de5cad91a075e6618dffdb04` |
| New York | 14:25–15:50, every 5 min | **14:25 UTC / 19:55 IST**, epoch `1796307900` | 14/18 | `41abaf800216ac8dd547cfd1871d43091fcd82cc0c2f00648dccba15931a47f9` |

At :00, :50 and :55 the clock fails the funding rule. A decision expires at **slot + 60 seconds**, including acquisition of private evidence and submission. Public collection starts its lagged Binance prefetch near slot − 25 seconds and the Delta capture around slot + 2. The rule needs all four signed directions, seven original Binance feature times per coin, 24 closed Delta bars per coin with an active preceding bar, and fresh, correctly ordered books with sufficient displayed size on the selected side.

### During an already authorized experiment

From the repository's `crypto-trader-skills/research/new-strategies` directory, set `$slot` to the UTC epoch of the **specific current receipt**. The following read-only check verifies that receipt from its registered folder, recomputes the frozen rule and reports the public input digest and file digest.

```powershell
python -B positioning_session_handoff_check.py --slot $slot
```

Only `public_signal_verified` identifies public evidence to take to private admission. Record the reported `market_input_sha256`, receipt SHA, slot and expiry. The market digest is computed over the original features, history, products and books; its value cannot be known before the observation. The private controller reloads it internally and binds it to the verified account, rule, study and slot. There is no digest override on its command line. Rule SHA is `b869ebc48f133c44e87e1d2b88ca8a8ec2d568c669374b02a0b6ad06d4e1bf3d`; account-study SHA is `6d3bb7297d93393f2b4dea30209fe85c35206f98767ada76f6cb87d1ded12e78`.

For a **read-only private preview**, the tested runtime invocation is:

```powershell
uv run --offline --no-project --with delta-exchange-mcp==0.7.2 python -B ioc_live_study.py --preview-slot $slot
```

If the original one-batch experiment is authorized at that still-current clock, the existing operator command is:

```powershell
uv run --offline --no-project --with delta-exchange-mcp==0.7.2 python -B ioc_live_study.py --arm-slot $slot
```

Arming repeats all checks. A prior preview is optional and does not reserve a cohort or extend the clock. Default arming uses current leverage. Neither a public pass nor a successful import establishes account authorization. The controller requires authenticated `india_testnet`, the cross-study mutex, no earlier unresolved or consumed cohort, linked day postings, clear orders/inventory, the original legacy holds and no study hold. It checks four distinct products, fresh private books and mark (maximum three seconds), 3 contracts each, original price caps, combined margin within 80% of available USD, at most 5× leverage, $10 per-leg planned loss and the $30 daily budget. Each subsequent entry requires verified protection of earlier filled legs. Preserve the campaign's applicable quota reserve before dispatch.

### Missed clock or interruption

If the receipt is pending, recheck only within its original minute. For `missed_prefetch`, expired, absent signed directions, stale or inconsistent records, or private risk veto, record the outcome for that clock. Continue with the next separately registered clock if the original cohort remains unused. Preserve original receipts; a reconstructed historical signal cannot enroll. When ownership or an order acknowledgement is uncertain, reconcile the existing journal before considering any fresh entry. For an already-owned cohort use:

```powershell
uv run --offline --no-project --with delta-exchange-mcp==0.7.2 python -B ioc_live_study.py --recover
```

Recovery has authority only over the existing cohort, including owned reduce-only exits. The ten-minute deadline runs from the first confirmed fill. A lost acknowledgement, partial entry, refused order or unverified settlement must be classified from private evidence; only linked fills and wallet postings establish net P&L. A previously completed cohort consumes the allowance in later windows. A timeout, a lock file on disk or `not_verified` alone does not identify whether an order reached the venue.

**Verification.** The regular project virtual environment lacked the MCP Python client on this host. The offline pinned invocation above successfully imported the client and controller, found the version-matched server and displayed all three command modes. Forty offline fixtures passed, including both session schedules, replacement of a slot or digest, original-minute expiry, a skipped prefetch, signed mixed-direction fills, partial execution, missing acknowledgement, current-margin veto, shared locking and recovery without a duplicate cohort. No authenticated command or trading worker was started for this audit. [Public checker](positioning_session_handoff_check.py) · [New offline fixtures](positioning_session_handoff_fixtures.py) · [Existing controller](ioc_live_study.py) · [Original study terms](round6-execution-study.md)
