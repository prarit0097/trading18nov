"""Seal the independent R88 proof and backtest workbook rows."""
from decimal import Decimal as D
import json
from pathlib import Path
import sys

sys.dont_write_bytecode=True
from replay_fmz5530_r88 import FIRST_FULL, PNG_SHA, ROOT, SEED, SOURCE_SHA, START, STOP, WARMUP, h

PRIMARY="fmz-round88-5530-inverse-fisher-rsi.json"
EVIDENCE="fmz-round88-5530-inverse-fisher-rsi-evidence.json"
PUBLISHER="https://www.fmz.com/lang/en/strategy/432783"
IMAGE="https://www.fmz.com/upload/asset/16880deee5b6151bec0.png"
ARCHIVE="https://github.com/fmzquant/strategies/blob/7853bb2bf262c4567ac238d3552d97f0e50cb801/%E9%80%86%E5%90%91%E8%B4%B9%E5%B8%8C%E5%B0%94RSI%E5%B9%B3%E5%9D%87%E7%9C%9F%E5%AE%9E%E8%8C%83%E5%9B%B4%E5%A4%9A%E6%97%B6%E9%97%B4%E6%A1%86%E6%9E%B6%E7%AD%96%E7%95%A5Inverse-Fisher-RSI-Moving-Average-Multi-Timeframe-Strategy.md"
TRADINGVIEW="https://www.tradingview.com/script/UfLWnWQ6-Inverse-Fisher-RSI-MTF2/"

def read(file):
    return json.loads((ROOT/file).read_bytes())

def save(file,data):
    (ROOT/file).write_text(json.dumps(data,ensure_ascii=False,indent=2)+"\n",encoding="utf8",newline="\n")

def main():
    ledger=read("fmz5530-replay.json")
    digitizer=read("fmz5530-raster.json")
    independent=read("fmz5530-pine-independent.json")
    trace=digitizer["profiles"]["prewarmed"]["best_phase_for_daily_positions"]
    assert (trace["compared"],trace["mismatch"],trace["unknown"])==(368,0,2)
    assert h(ROOT/"fmz5530-publisher.md")==SOURCE_SHA and h(ROOT/"fmz5530-author.png")==PNG_SHA
    artifacts={file:h(ROOT/file) for file in (
        "fmz5530-publisher.md","fmz5530-author.png","fmz5530-replay.json","fmz5530-raster.json","fmz5530-pine-independent.json",
        "fmz5530-normalized.pine","fetch_fmz5530_r88.py","replay_fmz5530_r88.py","digitize_fmz5530_r88.py",
        "verify_fmz5530_pine_r88.py","assemble_fmz5530_report_r88.py",
    )}
    results=[]
    checks={}
    diagnostics={}
    uncertainty={}
    for pair,record in ledger["market"].items():
        result=record["primary"]["stats"]
        proof=independent["market"][pair]
        assert proof["same_scored_tape_for_explicit_bool_coercion"] and len(proof["prefixes"])==8
        assert proof["hourly_equity_rows_compared"]==8904 and len(proof["closed"])==result["trades"]
        assert D(result["funding"])==D(proof["closed_funding"])
        assert D(result["after"])==D(result["gross"])-D(result["fees"])
        assert D(result["net"])==D(result["after"])+D(result["funding"])
        assert D(result["minimum_hourly_conservative_margin_surplus_at_unlevered_notional"])>0
        assert WARMUP in record["diagnostics"]["warmup_signal_path_days_matching_30"]
        results.append({
            "id":5530,"market":pair,"group":"FMZ author-anchored prewarmed inverse Fisher RSI · comparable public-market costs",
            "period":"2022-11-13 16:00 UTC to 2023-11-19 16:00 UTC exclusive",
            "exit":"Opposite threshold reversal at next UTC day open",
            "interval":"1d","archive_interval":"1h","currency":"USDT","trades":result["trades"],"unsettled":1,
            "gross_wins":result["wins"]["gross"],"fee_wins":result["wins"]["after"],"net_wins":result["wins"]["net"],
            "gross":float(D(result["gross"])),"fees":float(D(result["fees"])),"after_fees":float(D(result["after"])),
            "execution":0.0,"funding":float(D(result["funding"])),"net":float(D(result["net"])),
            "gross_dd":float(D(result["closed_drawdown"]["gross"])),"fee_dd":float(D(result["closed_drawdown"]["after"])),
            "net_dd":float(D(result["closed_drawdown"]["net"])),
            "net_dd_pct":float(D(result["closed_drawdown"]["net"])/SEED),
        })
        checks[pair]={k:proof[k] for k in (
            "prefixes","same_scored_tape_for_explicit_bool_coercion","hourly_equity_rows_compared",
            "host_btc_witness","full_fees","closed_funding","unclosed_funding"
        )}
        diagnostics[pair]=record["diagnostics"]
        uncertainty[pair]={"scored":result,**{name:aux["stats"] for name,aux in record["other"].items()}}
    host=uncertainty["BTCUSDT"]["host_simulated_quote_as_recovered"]
    assert checks["BTCUSDT"]["host_btc_witness"]["closed_gross"]=="5072.968"
    assert D(host["gross"])==D("5072.968") and D(host["all_commissions_positive"])==D("353.7891601")
    assert D(host["publisher_position_pnl_price_witness"])==D("36672")
    save(EVIDENCE,{
        "id":5530,
        "classification":"Author-chart-anchored dated replay. Original literal Pine function typing remains unresolved outside the finite scoped witness.",
        "sources":{"publisher":PUBLISHER,"publisher_receipt":IMAGE,"source_archive":ARCHIVE,"original_2018_publisher":TRADINGVIEW,
                   "official_fmz_clock_and_configuration":"https://www.fmz.com/user-guide/backtesting-system/backtest-configuration-and-saving",
                   "official_fmz_simulated_quote_rule":"https://www.fmz.com/user-guide/backtesting-system/backtest-modes-and-order-matching",
                   "binance_fee_example":"https://www.binance.com/en-AU/support/faq/detail/360033544231",
                   "binance_funding_fields":"https://developers.binance.com/docs/derivatives/usds-margined-futures/market-data/rest-api/Get-Funding-Rate-History",
                   "binance_mark_candles":"https://developers.binance.com/docs/derivatives/usds-margined-futures/market-data/rest-api/Mark-Price-Kline-Candlestick-Data"},
        "verified_historical_inputs":ledger["manifest"],"artifacts_sha256":artifacts,
        "publication":{
            "initial_usdt":50000,"market":"Binance USD-M BTCUSDT perpetual","time_zone":"UTC+08 display",
            "saved_start":"2022-11-14T00:00:00+08:00","saved_end":"2023-11-20T00:00:00+08:00",
            "terminal_partial_btc_bar_utc":["2023-11-19T00:00:00Z","2023-11-19T16:00:00Z"],
            "terminal_partial_btc_bar_hours":16,"terminal_partial_btc_archive_ohlc":["36580.90","36720.90","36380.00","36575.10"],
            "native_reported_events":133,"native_closed_gross":"5072.968","native_fee_all_fills":"353.7891601",
            "native_margin":"3662.1901","native_open_pnl":"50.099","native_estimated_return":"4249.329682961004",
            "native_max_drawdown_pct":"17.491",
            "native_quote_evidence":"67 alternating model orders contain 133 one-unit legs. Next UTC daily opens, a 0.001 adverse simulator-side price adjustment per fill and 0.01% commission reproduce exact native closed gross and total charges. The final long price 36621.901 at 10% margin yields 3662.1901. The older Nov 18 16:00 UTC venue open of 36672 exactly implies the native reported open P&L. The traded terminal candle price is a separate later observation.",
            "native_remaining_gap":"The original engine-specific funding ledger, reported max drawdown method and estimated return remain unreproduced. The return residual after native gross, open P&L and fees is -519.948156938996 USDT. Screenshot totals constrain the execution model without exposing private order IDs or simulator settings.",
            "raster":digitizer
        },
        "portable_market_scope":{
            "publication_start_ms":START,"first_full_signal_day_ms":FIRST_FULL,"end_ms_exclusive":STOP,
            "indicator":"Five-period Wilder RSI, default one-period WMA and the archived Fisher exponent in a stable equivalent representation. The preserved FMZ article explicitly defines crossings above +0.8 and below -0.8. Both that interpretation and the documented diagnostic of explicit Boolean-to-1/0 produce identical sampled fills after warmup for these exact BTC and ETH files. The original archived Boolean remains untyped by strict Pine.",
            "history":"30 completed prior UTC daily observations populate Wilder RSI. Any prewarm length of 11–44 days reproduces the same scoped signals for both markets. Signal orders are enabled from the first complete UTC day. Initial and terminal partial days are outside the confirmed signal window. The terminal partial 16 hours still marks equity.",
            "fills":"One source-supported BTC unit or one declared ETH transfer unit, no stacking, next UTC day open using the first 1h trade candle. One ending open position per asset. Daily UTC close signals cannot execute on the same completed input. Eight clipped data prefixes per market preserve every scoped signal and earlier order.",
            "fees":"0.05% modeled regular-user taker per side on both markets, no baseline price-impact adjustment. The exact native simulator-equivalent fee/quote match is a separate BTC diagnostic.",
            "funding":"All 1113 8-hour settlement rate rows per market are from Binance including raw millisecond offsets. Use the API-reported settlement mark when present. Older missing settlement marks use the exchange’s checksummed corresponding 1h mark open as a proxy. Exact-boundary funding is attributed to the pre-existing position and later millisecond offsets to the position then active. A day missing from the monthly mark archive was recovered from the exchange checksummed 2023-02-24 daily archive for each market.",
            "mark_and_risk":"Mark-to-market hourly using official mark closes. At all observed hours the stress-mark equity covers full open notional. Native-specific liquidation rules and live execution lie outside this historical scope. Closed drawdown uses realized closed P&L from initially 50,000 USDT. The workbook percent uses the starting seed as denominator. Open and terminal marked equity are reported separately.",
        },
        "strict_compiler_diagnostic":independent["legacy_compile_diagnostic"],"independent_checks":checks,
        "parameter_evidence":diagnostics,"sensitivity":uncertainty,"results":results,
    })
    ev=h(ROOT/EVIDENCE)
    save(PRIMARY,{
        "classification":"Verified authored-price-clock scope with native BTC parts reconciled and common fee modeling. Literal mixed Boolean coercion and native aggregate P&L remain unresolved beyond the scoped proof.",
        "coverage":[[5530,"Tested · native BTC execution witness and normalized replay",
            "The published BTC chart matches all 368 readable prewarmed position samples. Modeled 133 legs, closed gross, commission, margin and an older position mark jointly reproduce publisher figures. FMZ prose and Boolean 1/0 have identical scored BTC/ETH paths with causal warmup. Independently reconciled 143 closed trades with common fees and venue funding. Native return accounting remains separate."]],
        "results":results,"source_report":EVIDENCE,"source_report_sha256":ev,
        "verifier":"assemble_fmz5530_report_r88.py",
    })
    for row in results:
        print(row["market"],row["trades"],row["net_wins"],row["gross"],row["net"],row["net_dd"])
    print("EVIDENCE",ev,"COMPANION",h(ROOT/PRIMARY))

if __name__=="__main__":
    main()
