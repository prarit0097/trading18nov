# 796 entry-price and order-state controls

The 17:49:06 UTC book and 52 following signed prints support exact source branch checks. The three offline runs share the original strategy program and 2014 market evidence.

| Entry condition | Take-profit condition | Result in the source replay |
|---|---|---|
| Modeled fill at the displayed 508.50 ask | Acknowledged order persists at 509.5170 | Buy print 464478 trades through the limit |
| Modeled fill at the 508.60 entry cap | Acknowledged order persists at the higher target | No buy print trades through the limit |
| Modeled fill at the displayed ask | Target disappears without a fill | Source records success with 1 BTC still open |

Eight of 11 one-cent entry price controls have a strict signed print through the original four-decimal target. Seven survive a separate upward-cent sensitivity. Neither result determines the native 2014 adapter price conversion. The account, post-start quote validity, resting order and removal states come from the conditional test. No historical trade score was credited.

Run verify-lifecycle4762.cjs with the pinned 4762.md source, the signed trades archive, the [prior evidence report](../round107-4762/fmz-native-round107-4762-796-overlap.json) and an output JSON path. The verifier checks both input hashes. [FMZ strategy](https://www.fmz.com/strategy/3648) · [FMZ numeric formatting](https://www.fmz.com/bbs-topic/5447)
