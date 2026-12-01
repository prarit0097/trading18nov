# Hummingbot #5962 AI Livestream historical callback and order admission

The producer trains from Binance spot BTC/USDT one-second candles and publishes on the BTC topic. The inherited controller defaults subscribe to WLD. The replay explicitly binds the controller to the producer's BTC topic and Binance USD-M BTCUSDT, retaining its inherited 50% directional thresholds, 100 USDT total quote allocation and two slots per side. The original deployed weights, configuration and message log remain unavailable. [Pinned QuantsLab producer and notebooks](https://github.com/hummingbot/quants-lab/tree/3ea4e095d6cff3f006e2bbf3688eb3d220e86df1/research_notebooks/eda_strategies/ai_livestream), [Pinned Hummingbot controller](https://github.com/hummingbot/hummingbot/blob/3351adad0a09f6a57a202219d3e52fe794672421/controllers/directional_trading/ai_livestream.py).

The February model reconstruction was fixed before the March 4, 6 and 7 evaluation dates. All 288 fifteen-minute grid checks were neutral. A larger diagnostic scanned 255,372 causally visible feature rows and found four apparent short crossings on March 7 in two separate runs. Both run starts triggered a short in the exact 1,000-candle producer and controller at 11:27:51 UTC and 12:18:32 UTC. The short probabilities were 50.0113392619% and 50.0139789883%. Each was cross-checked against the original full-feature-frame prediction. The expanding-window diagnostic can seed indicators differently and does not certify an exhaustive count of exact signals. [Binance public candle data](https://github.com/binance/binance-public-data).

The pinned controller allocates 50 USDT per slot before quantization. Binance specified a 100 USDT BTCUSDT USD-M minimum in November 2023 and identified 100 USDT as the existing level before reducing it to 50 in April 2026. Both March 2025 cases reached the exact connector's local notional rejection branch even when rounding was disabled to isolate that gate. Separate artificial larger controls reached a local placement stub. The real signed futures tape had post-signal sells. The exact date's top-of-book archive returned HTTP 404, and the available sparse depth data contains aggregate percentage bands. No modeled market fill, open exposure, fees, funding, win rate or P&L is assigned. [2023 Binance minimum adjustment](https://www.binance.com/en/support/announcement/detail/e4384cba297a4bd2a154be644d5d76f9), [2026 Binance minimum adjustment](https://www.binance.com/en/support/announcement/detail/10999fd17dc045de801c0c78ab29e6fc).

A separate investigation reconstructed the failed official notebook input request from the preserved execution metadata. Its request started on September 9, 2025 at 14:06:45.934286 UTC and reported the connection error at 14:06:45.976000 UTC. The actual publisher CLOB method requested the preceding three days from September 6 at 14:06:45 UTC. Replacing the failed input with the public archive gave 259,200 complete candles through September 9 at 14:06:44 UTC. In this counterfactual reconstruction, the September 10 held-out grid produced 96 neutral exact callbacks and the 80,230-row expanding diagnostic yielded zero crossings. A conservative per-tree leaf bound rules out short probability above 0.5 for this particular reconstructed forest. It does not rule out long signals, and says nothing about the unrecovered deployed weights. [Pinned CLOB source](https://github.com/hummingbot/quants-lab/blob/3ea4e095d6cff3f006e2bbf3688eb3d220e86df1/core/data_sources/clob.py).

## Reproduction

Keep the R72 input-manifest-verified upstream code and February candle files in the previous independent scratch directory. Use the exact source paths and input archives named in the evidence JSON. The new dataset and captured publisher source stay out of Git.

```powershell
python stage_ai5962.py
python stage_sept5962.py
python stage_execution5962.py
uv run --offline --no-project --python 3.13 --with pandas-ta==0.4.71b0 --with scikit-learn==1.7.0 --with pandas==2.3.3 python replay_ai5962.py
uv run --offline --no-project --python 3.13 --with pandas-ta==0.4.71b0 --with scikit-learn==1.7.0 --with pandas==2.3.3 python verify_publisher_clock_5962.py
python verify_ai5962_gate.py
```

The Sept clock verifier checks the raw `clob.py` against its pinned digest. The gate verifier checks the five exact Hummingbot sources at the URLs and hashes in the main report. The positive control uses an offline recording stub. No exchange account, live or demo order endpoint is called.
