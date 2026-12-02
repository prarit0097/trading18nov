# FMZ #2954 causal weekly levels and cutoff witness

Status remains pending. FMZ documents close-time alignment for explicit lookahead_off and gives it as the implicit default starting at Pine v3. TradingView documents open-time lookahead for its legacy v2 security function. The pinned source declares v2 but uses the later namespaced request without an explicit merge setting, so the original FMZ behavior remains unresolved.

The verifier reconciles 347 complete UTC days and 49 native Thursday-aligned weeks to hourly OHLC. A weekly candle becomes knowable at Thursday 00:00 UTC. The source's weekly change gate admits that value on the Thursday chart day in the confirmed diagnostic. Daily closing-price execution can first affect a working order at Friday 00:00 UTC.

| History available to the diagnostic | First strict long trigger | First strict literal-zero short trigger after the candidate long |
| --- | --- | --- |
| Native warmup | 20,500.1 USDT at October 26, 2022 08:00 UTC hour | 17,917.7 USDT at November 8, 2022 19:00 UTC hour |
| From first complete publication week | 17,430.1 USDT at December 13, 2022 09:00 UTC hour | 16,654.9 USDT at December 16, 2022 23:00 UTC hour |

The source first passes na for the long quantity. The declaration asks for 100% default equity sizing. The disabled short branch still supplies a literal zero to the opposite stop. The documentation does not establish how the original FMZ runtime handles this opposite stop or resolves initial sizing. The default end date in 2100 yields no explicit close within the archived market window.

The cutoff fixed by the public end date uses the source's April 11, 2023 date inputs. A UTC daily bar opening April 12 first passes the source condition. In the diagnostic its close call can execute at April 13 00:00 UTC, at the next UTC day boundary. The corresponding native market open is 29,874.9 USDT. A resting long at that time and exact fill would require a native receipt.

Binance's historical endpoint supplied 520 matching native funding timestamps, including 444 equal rates. All 520 results omit settlement marks. The funding event closest to the candidate exit is April 13 00:00:00.027 UTC at a rate of 0.00006665. Binance's earlier regular-account fee announcement lists 0.020% maker and 0.040% taker. The FMZ fee settings remain unavailable.

FMZ's Copy and Backtest link routes to sign-in. Its public local backtesting engine supports JavaScript and Python and explicitly excludes Pine. An authorized native run must show version-2 merge values, runtime initialization, opposite stop treatment, fee and funding postings, and the complete order ledger.

## Reproduce

Use Python 3.11 or later from this directory. Pass the full path to the Round 107 publisher feed registry to each script. First run stage_2954_causal_close.py to fetch data. Then run verify_2954_causal_close.py to check the preregistration, pinned source, and stable feed digests and produce round108-2954-causal-close.json.

[FMZ source](https://www.fmz.com/strategy/430572) · [FMZ Pine documentation](https://www.fmz.com/doc/9293) · [TradingView v2 lookahead](https://www.tradingview.com/pine-script-docs/v3/essential/context-switching-the-security-function/) · [FMZ local engine](https://www.fmz.com/user-guide/backtesting-system/local-backtesting-engine) · [FMZ backtest authorization](https://www.fmz.com/user-guide/extended-api-interface/ai-integration) · [Binance earlier fees](https://www.binance.com/en/support/announcement/detail/360037673592)
