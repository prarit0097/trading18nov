# December 5 auction capture and handoff

This collector reads public prices once for the predeclared Coinbase maintenance event. It does not send account requests or place orders. Building and exercising it used local synthetic feeds. No live observation or entry witness is implied by a passing fixture.

Before an authorized future run, the coordinator checks available five-hour and weekly usage and the owner’s stop state. From this directory, `python -B auction_reopen_capture.py watch` waits locally for the original detector. `record` consumes an already published handoff once. With no argument the command only describes the interface. A second invocation cannot replace an existing capture. Keep the process on the detector’s Windows host because its monotonic timer is part of the evidence. A STOP file in the study base, detector or capture directory stops recording. Timing and data failures leave missing evidence; they do not trigger a retry.

The base directory is `F:/Trade-research-scratch/auction-reopen-dec05`. The observer first runs the detector’s offline handoff verifier against the original poll bodies, clock receipts and any earlier grid polls. It derives T from the first valid receipt, D=T+118 s, E=T+120 s and X=T+720 s. The primary multiday study’s December 5 session reserves 18:28:21–18:45:48 UTC including its enrollment period. Overlap is recorded as `priority_reserved`, with no socket launch. This version does not adopt a second recorder’s data.

## Capture directory

- `registration.json` identifies the verified detector file by hash and records its original clocks, wall/monotonic anchor and socket script digest. `wire.jsonl` uses continuous zero-based global sequence numbers. Every record includes `seq, ms, mono_us, e, kind, msg`. Venue messages additionally preserve the original UTF-8 message text in `raw`; each can be compared with its parsed `msg`. A local watermark appears roughly every 100 milliseconds. It establishes receiver progress only. The raw three-source envelopes preserve subscription acknowledgments, closures, errors, original venue timestamps, prices and sizes.
- `probe-<UTC target>.json` preserves the original Google/Microsoft samples and begin/finish wall/monotonic stamps, or a specific missed-cut error. Separate earlier probes target D, E and every following minute through X (12 files if complete). The downstream scorer determines whether a given proof establishes true UTC and the required timing under 500 ppm drift.
- `products.raw` is the unchanged, bounded public Delta product-list response. `products.json` binds its exact SHA-256, URL, local capture times and four product projections. An incomplete catalog or unsupported metadata leaves `products-error.json`. The Delta scorer independently validates the actual raw bytes and timing before using terms.
- The supervisor invokes the separate spot scorer’s `write_witness(base)` once after D’s conservative upper time and before E’s lower time if possible. A successful return alone does not establish a valid witness. Read the scorer’s proof and post-write timing. A missing witness or rejection stays missing.
- `socket-end.json` binds the exact callback bytes by SHA-256, total byte count, record count and termination reason. `end.json` binds that terminal receipt. A sealed stream can still lack a valid quote, subscription, clock, mark path or signal.
- `python -B auction_reopen_capture_checks.py` exercises source subscriptions, lossless fixture envelopes, monotonic bounds and priority exclusion, original metadata hashes, partial catalogs and a full virtual-clock run through all 12 probe targets and the single before-entry witness opportunity. The virtual run and simulated Node sockets contact no venue.

## Offline verification after capture

Run the saved-path scorer from this directory with the study base, after the original recorder ends.

    python -B auction_reopen_delta.py --base 'F:/Trade-research-scratch/auction-reopen-dec05'

This command verifies the handoff, terminal hashes, just-in-time witness, product catalog and original Delta quote and mark path. It contacts no venue. The output separates missing data, rule vetoes, incomplete settlement and priced public estimates. A passing cost-stressed estimate can warrant another independent event. It counts as zero account fills and does not by itself qualify a strategy.

The separate Kraken spot comparison reports `scored` when all its arms have quote bounds, `partial` when only some do, and `unknown` when none can be priced. A qualifying Coinbase-to-Kraken direction witness can coexist with unknown spot outcomes if the later quoted quantities are too small. The per-arm records retain that depth decision. Source publication-time corroboration remains a separate diagnostic from local quote receipt timing.

[Event registration](auction_reopen_protocol.md) · [Detector handoff](auction_reopen_detector.py) · [Capture supervision](auction_reopen_capture.py) · [Raw public recorder](auction_reopen_socket.mjs) · [Offline checks](auction_reopen_capture_checks.py)

