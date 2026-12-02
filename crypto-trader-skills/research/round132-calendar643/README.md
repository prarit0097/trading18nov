# FMZ #643 configured BTC delivery calendar

The public source ships with a BSV preset and the author allows configuring venue and market. This test uses OKX BTC inverse futures expiring July 3, July 10 and September 25, 2026, corresponding to the author's current-week, next-week and quarter roles. A replay setup supplies the BTC settings, a flat position and collateral. It preserves the 2 percent entry threshold, 0.3 percent exit threshold, three-second polling interval and original trade branches. The available archive covers July 1 plus 51 hours of completed warmup. [Published FMZ source](https://www.fmz.com/strategy/157635) · [OKX contract adapter](https://www.fmz.com/syntax-guide/exchanges/cex/okx) · [OKX archive](https://www.okx.com/en-us/historical-data)

The exact source evaluated 28,799 complete polls and required no order calls. An independent scan of 172,794 directional checks found a maximum normalized opening spread of 0.0944 percent. Archived venue quotes and minute closes are recorded by native contract identifier. The freshest subset includes 26,467 polls with all quote ages at most five seconds. A separate bound allows staggered quotes within five seconds and either a completed or forming hour's indicator values. The worst spread in that bound was 1.114 percent, below the entry rule. Historical FMZ response times, original account state and the trade helper's actual execution remain unverified. The fixtures separately exercise two-leg entry and exit calls. The workbook result has zero orders, realized P&L, fees and realized drawdown, with an undefined win rate. [Historical gate check](independent-gate.json) · [Exact source and fixtures](native-proof.json) · [Clock sensitivity](clock-sensitivity.json)

Use the two manifest files to obtain the thirteen named public inputs in a scratch directory. Their hashes are recorded alongside their URLs. Place the scripts in the same scratch directory, with the pinned FMZ Markdown at a separate path.

    python -B clock_bound.py SCRATCH
    node native.cjs SCRATCH PINNED_643_MARKDOWN

The clock verifier first rebuilds the historical inputs. The source runner then verifies the pinned Markdown digest and completes the exact source at the tested clocks. [Trade and quote input manifest](market-receipts.json) · [Candle input manifest](candlestick-receipts.json)

The [separate #4855 report](round132-4855-btc-daily-gate.json) reuses the September BTC quarter quote archive. Save its additional public OKX daily candle response as turtle-quarter-daily.body in scratch and use its pinned FMZ source.

    python -B turtle_gate.py SCRATCH PINNED_4855_MARKDOWN
