# Hummingbot #5962 original prediction pipeline recovery

The first-party QuantsLab notebooks and MQTT producer drive the original controller. The verifier rebuilds the published random forest using three days of official one-second BTC/USDT spot candles, then exercises the unmodified producer and controller handler with a separate day's closed candles. The source label loop was also checked under both pandas modes. [Research report](../nonpine-round72-hummingbot-ai-livestream-5962.json) · [Input checksums](input-manifest.json)

Copy the verifier and manifest into a scratch directory. Download each listed public input to its manifest filename. Run the following from that scratch directory to recreate the result.

```powershell
uv run --no-project --python 3.13 --with pandas-ta==0.4.71b0 --with scikit-learn==1.7.0 --with pandas==2.3.3 python verify_ai5962.py
```

The script verifies all inputs before executing training cells or controller code. It uses a local callback in place of the broker, and runs the source with history available at the close of each candle. The first 240 full callbacks are the exact 1,000-bar test. The full-day expanding-window screen uses a different EMA warmup and remains a separate diagnostic. Archived source training data and saved weights from the original deployment remain unavailable. [Verified callback receipt](ai5962-closed-candle-witness.json)
