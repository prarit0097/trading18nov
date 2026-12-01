# Hummingbot Hedge #5994 inventory sensitivity

Use the [Round 100 #5994 archive manifest](../round98-5994/nonpine-round100-hummingbot-hedge-5994-btc-rebalance-boundary.json) for the market CSV and funding filenames and hashes. Keep the Round 66 pinned source files and verifier in a separate scratch folder. Use Python 3.13 with pandas, Pydantic and PyYAML.

```text
python run_5994_scale.py --round100 ROUND100_CODE --round66 ROUND66_SOURCE --data MARKET_INPUTS
python run_5994_scale.py --round100 ROUND100_CODE --round66 ROUND66_SOURCE --data MARKET_INPUTS --verify-only
python assemble_5994_scale.py
```

The two factors were fixed before replay. The dates were already examined at the publisher's original size. Each date and factor is an independent portfolio reset. The first accepted sale establishes the anchor. Only later fills that return to the post-initialization position enter the closed incremental ledger. The reported drawdowns distinguish the realized sequence of closed overlays from the worst within-cycle bid/ask mark excursion. Fees and funding use the identical regular-fee and public funding assumptions in Round 100. Public quotes and funding evidence supports a modeled sensitivity and leaves the original Bybit testnet deployment unresolved.
