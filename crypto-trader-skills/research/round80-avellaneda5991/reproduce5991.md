# Hummingbot Avellaneda market making #5991 reproduction

The pinned original Binance ETHBTC startup fixture specified a one-hour window on November 18, 2021, in an unspecified local timezone. The original public signed trades were available. The corresponding order book remained unavailable through the free sources checked. The adjacent November 1 ETHBTC tape had no price interaction with the original 2% minimum-spread quotes. The fulfilled test scope here is a separately disclosed November 1 alternate.

The alternate starts with a 14:50 UTC indicator warm-up and uses the 15:00–16:00 UTC decision window. It preserves the risk factor, 60-second refresh and post-fill wait, quote optimization, and both indicator buffers. It sets one 0.1 ETH order per side and uses the source defaults for minimum spread, size shaping, and hanging orders. Starting ETH and BTC match the earlier equal-value fixture. The Binance BNB fee deduction is modeled with 1 BNB initially and an official contemporaneous prior BNBBTC print to value each fee. The venue fee tier and rounding remain unknown.

Keep `round80/avellaneda5991` beside the existing `round67/avellaneda5991` and `round66/pmm5996` scratch trees. The latter directories hold the pinned source and earlier market inputs. Fetch the ETHBTC five-level snapshots, BNBBTC trade ZIP and its `.CHECKSUM`, and the raw ETHBTC minute gzip files listed in the report. Raw market archives stay local. Public source URLs and data SHA-256 digests are specified in the report. PowerShell requires `ConvertFrom-Json -AsHashTable` when opening a report with case-sensitive native Binance frame fields such as `b` and `B`.

Use Python 3.13, NumPy 2.2.2, SciPy 1.16.0, and PyYAML 6.0.3. Run offline.

```powershell
py -3.13 replay5991.py
py -3.13 replay5991.py exact-action5991-repeat.json
py -3.13 verify5991.py
```

The two receipts match exactly. The verifier independently compares all 132 fill witnesses against the Binance day ZIP, checks optional fee valuation against the native BNBBTC archive, and checks the four first-level closing prints plus its opening print against raw venue frames. It verifies that the last native order cancellation was acknowledged at 16:00:54.250 UTC. The 0.2253 ETH residual remained open. The report separately discloses the one 0.1 ETH FIFO tranche net loss and the marked value of the portfolio delta. The workbook companion preserves pending coverage without recording these as a flat closed-strategy trade.
