# Hummingbot Multi Grid Strike #5981 reproduction

The original Derive ETH-USDC sample remains unscored. Its declared 300 USDC becomes a 2,697 USDC allocation in the published controller, requested HEDGE is unsupported, and the pinned Derive connector does not apply the requested 5× leverage. Public signed 2025 prints establish the historical venue activity. A compatible timestamped book and the historical settlement needed for that Derive replay remain unavailable.

The scored source-portability test uses two enabled `MultiGridStrike` grids on Binance ETH-USDT spot, each allocated 50% of the published example's 1,000 USDT. Both use the same pinned example geometry and parameters, derived only from the first completed March 1, 2026 candle. The two grid IDs share one chronological book, signed-print capacity and spot-wallet ledger. They generate dependent fills in one session. The report includes the first-party check in which all 68 fill requests are allocated to 39 native prints, with each print quantity debited across both grids. Both native barriers terminate with zero residual grid inventory or orders.

## Run offline

Keep `round80/derive5981` beside `round69/grid5978` and `round73/multigrid5981`. The earlier directories contain the pinned source stagers, native AST host and exact market archives. The report lists the corresponding public URLs and hashes. The original public market files are reused from these directories without copying raw archives into the release. Use Python 3.13, NumPy 2.2.2, Pydantic 2.12.5 and PyYAML 6.0.3.

```powershell
py -3.13 replay5981.py
py -3.13 replay5981.py multi-actions5981-repeat.json
py -3.13 verify5981.py
```

The two replay receipts match byte for byte. The verifier independently checks native limit admission, aggregate-print capacity and time, realized P&L and availability of starting collateral. It captures exact serialized Binance order payloads in memory without making an authenticated request. The scope uses **0.10%** modeled fees per side, zero spot funding, and separately tracks the ETH fee reserve. Closed net drawdown is measured from the chronological closed ledger. The report preserves the modeled intraperiod drawdown separately.
