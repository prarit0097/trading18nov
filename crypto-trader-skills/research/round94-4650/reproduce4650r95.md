# FMZ #4650 historical feed and stop-basis evidence

The current public FMZ history service supplies the original BTC/USDT perpetual trading interval. Its 7,632 completed hourly OHLCV rows agree exactly with Binance's checksum-verified monthly archives. One additional hour at the request's November 10 cutoff is truncated, outside the original run. Binance ETH hourly data for February agree 672 of 672. Each FMZ daily view has 318 of 318 complete UTC-aggregated daily OHLC matches with its hourly data and one August 16 volume discrepancy. The strategy uses OHLC, so the volume discrepancy does not affect its calculated limit.

The current FMZ manual says position average price includes handling fee. Six of 16 paired compatibility variants change gross P&L when that basis is applied, and no tested variant reproduces the publisher count, realized P&L and fees together. The earlier UTC next-hour 63-leg case matches the terminal loss with its assumed 0.001 USDT synthetic quote offset. Using the public venue's current 0.1 tick instead yields 24,961.100 USDT for that short and loses the exact terminal match. The current metadata cannot establish the historical simulator setting. [Pine strategy variables](https://www.fmz.com/doc/9293#strategy.position_avg_price) · [FMZ matching rules](https://www.fmz.com/user-guide/backtesting-system/backtest-modes-and-order-matching).

Two separately scoped first-lot examples verify market eligibility. The UTC branch has signed seller-aggressor entry evidence on February 9, then stop-side prints on February 13. The UTC+8 branch has signed seller-aggressor entry evidence on February 9 and later buyer-aggressor take-side prints on February 15. Both exceed their modeled initial position size after cumulative printing and show zero intervening full-hour conflicts. Those market prints cannot prove historical Pine order admission, queue or exact settlement. The saved FMZ screenshot does not disclose its trade-by-trade ledger or settings. Current FMZ's displayed winningRate compares profit samples, which does not recover the workbook's closed-trade metric. [Original dated public source](https://web.archive.org/web/20231206180135id_/https://www.fmz.com/strategy/431665) · [FMZ log and statistic documentation](https://www.fmz.com/user-guide/backtesting-system/reading-backtest-results).

## Reproduce

Keep this scratch directory beside the prior Round68 and Round91 scratch directories. The report records market URLs, checksum-verified inputs and public FMZ capture hashes. The FMZ response execution-time field can vary between independent downloads. Verify its normalized schema/data digest for repeat requests.

    python fetch4650r95.py
    python -B verify4650r95.py
    python -B audit4650r95.py

The public BTC archive, funding ZIPs and publisher screenshots are reused from ../../round91/stop4650/public. The independently attested signed tape ZIPs, February ETH archive and their SHA256 manifest are reused from ../../round68/4650. No order or account was accessed. The report remains pending with an empty score row list.

Report SHA256 08e97daeba962f8f95518cc5c0a7b437c585d6b4abe027202756e690c356314d.
