# FMZ #4426 first VET order boundary

The original 19-asset source loop uses the published five-second polling interval and BTC price benchmark. The historical inputs are the checked Round74 basket quotes and the new bounded VET native tape. The first action is a VET limit buy at 00:01:00 UTC on June 1, 2020. A 40 ms route is an explicit modeling assumption. Both quote clocks and contiguous exchange-time depth show enough displayed liquidity at the limit price for the full 20 USDT source cap. The arrival-time receipt book lags behind the exchange book.

The offline fixture supplies `false` and `json` to inspect the unchanged live branch. It models a fresh one-way account and an integer VET lot while the exact June 2020 venue minimum and step remain unavailable. It repeats the original source loop with an order ID and without one. Both paths raise during first-trade bookkeeping before a subsequent poll or close. Only the order-ID path calls cancel. The incremented trade counter counts the attempt in both fixtures.

```text
python -B verify_4426_first_native_order.py --repo <repository checkout> --folder <research data root>/round74/hedge4426/reproducibility
```

Keep `vet-native-receipt.json` next to the verifier. Download its exact public Tardis URL with `Accept-Encoding: gzip` when the captured payload is absent. The verifier checks the compressed and expanded digests. An optional `--venue-info` can supply a separately verified issuer `exchangeInfo` snapshot. The report records its date and fingerprint when present.
