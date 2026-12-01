# Reproduce FMZ #3820 historical result

Run the following with Python 3.11+ and Pillow installed, inside the directory holding these files. The first step fetches public market and publisher evidence. The second runs without internet.

    python fetch3820.py
    python verify3820.py

Optionally run python model3820.py for the larger clock, price and starting capital diagnostics. The verification uses exchange checksums, a pinned source and a hashed public screenshot, and compares an independently fetched FMZ history with primary venue candles. Every original workbook result is based on verified closed cohorts only. Each market has an additional ending open long, shown with its terminal mark and costs in the evidence report.

The BTC publisher receipt shows fifty thousand USDT initial capital, ten closed fills, 526.79 USDT gross, 26.70066 USDT fees and zero position in the upper account report. The five closed pairs reproduce those exact totals, and thirty daily exposure samples reproduce the historical P&L panel's position track. A separately rendered late long chart marker coincides with the additional modeled 1 BTC entry at Oct 14 23:10 UTC. The snapshot sections have different accounting cutoffs. Adding the reported estimated returns to seed, then applying the late position's 10% reserve, entry fee and signed funding, recovers the displayed 47,783.8 USDT available margin at its displayed precision. The closed-trade workbook metrics keep that open exposure separately marked.
