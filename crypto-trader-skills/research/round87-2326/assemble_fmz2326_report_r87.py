"""Seal the publication-bound strategy variants and workbook companion."""
from datetime import UTC, datetime
from decimal import Decimal as D
import json
import sys

sys.dont_write_bytecode = True
from digitize_fmz2326_r87 import ARCH, HOUR_ARCH, ROOT, START, STOP, digest
from replay_fmz2326_r87 import SEED, SOURCE_SHA

EVIDENCE="fmz-round87-2326-breakout-evidence.json"
COMPACT="fmz-round87-2326-breakout.json"
PAGE="https://www.fmz.com/lang/en/strategy/435488"
IMAGE="https://www.fmz.com/upload/asset/6314600bfe7988c227.png"
CODE="https://github.com/fmzquant/strategies/blob/7853bb2bf262c4567ac238d3552d97f0e50cb801/%E5%8F%8C%E9%87%8D%E7%A1%AE%E8%AE%A4%E7%AA%81%E7%A0%B4%E7%AD%96%E7%95%A5Breakout-Strategy-with-Confirmation-on-Multiple-Time-Frames.md"

def read(name):
    return json.loads((ROOT/name).read_text(encoding="utf8"))

def write(name, value):
    (ROOT/name).write_text(json.dumps(value,indent=2,ensure_ascii=False)+"\n",encoding="utf8",newline="\n")

def data_manifest():
    data=[]
    for pair in ("BTCUSDT","ETHUSDT"):
        for frequency,directory in (("1h",HOUR_ARCH),("5m",ARCH)):
            for month in ("2023-11","2023-12"):
                file=f"{pair}-{frequency}-{month}.zip"
                witness=(directory/(file+".CHECKSUM")).read_text().split()
                assert witness[0]==digest(directory/file)
                data.append({"filename":file,"sha256":witness[0],"source":
                             f"https://data.binance.vision/data/futures/um/monthly/klines/{pair}/{frequency}/{file}"})
        funding=f"funding-{pair}.json"
        data.append({"filename":funding,"sha256":digest(ROOT/funding),"source":
                    f"https://fapi.binance.com/fapi/v1/fundingRate?symbol={pair}&startTime={START}&endTime={STOP}&limit=1000"})
    return data

def main():
    files=("fmz2326-author.png","fmz2326-publisher.md","fmz2326-page.html",
           "fmz2326-raster-initial.json","fmz2326-replay-ledger.json","fmz2326-pine-independent.json",
           "fmz2326-clock-normalized.pine","digitize_fmz2326_r87.py","replay_fmz2326_r87.py","verify_fmz2326_pine_r87.py")
    artifacts={name:digest(ROOT/name) for name in files}
    assert artifacts["fmz2326-publisher.md"]==SOURCE_SHA
    raster=read("fmz2326-raster-initial.json")
    assert raster["red_utc_daily_open_phase_tests"]["0"]["matched"]==223
    assert len(raster["red_transitions"])==9 and max(x["error"] for x in raster["red_transitions"])<.5
    assert raster["green_candidate_line_fit"]["hourly_close"]["matched"]==221
    raster_example=raster["material_trace_difference"]
    assert raster_example["hourly_close_y"]<raster_example["day_open_y"]<min(raster_example["nearby_green_y"])
    ledger=read("fmz2326-replay-ledger.json")
    native=read("fmz2326-pine-independent.json")
    assert "security" in native["strict_original_compile_error"]
    primary=[]
    sensitivity={}
    for pair, cases in ledger.items():
        p=cases["hourly"]["stat"]
        assert p["closed"]==len(native[pair]["trades"])
        assert native[pair]["all_hour_end_equity_rows_reconciled"]==720
        assert len(native[pair]["causally_clipped_independent_prefixes"])==8
        assert D(p["net"])==D(p["after"])+D(p["funding"])
        assert D(p["funding"])==D(native[pair]["independent_closed_funding_signed"])
        assert D(p["after"])==D(p["gross"])-D(p["fees"])
        assert D(p["worst_close_margin_surplus_at_unlevered_notional"])>0
        sensitivity[pair]={k:v["stat"] for k,v in cases.items()}
        primary.append({
            "id":2326,"market":pair,
            "group":"FMZ Pine Compat · chart-evidenced hourly-close and UTC daily-open profile",
            "period":"2023-11-13 16:00 UTC to 2023-12-13 16:00 UTC exclusive",
            "exit":"Opposite crossover market reversal at next hour open",
            "interval":"1h","archive_interval":"1h","currency":"USDT",
            "trades":p["closed"],"unsettled":1,"gross_wins":p["gross_wins"],
            "fee_wins":p["fee_wins"],"net_wins":p["net_wins"],
            "gross":float(D(p["gross"])),"fees":float(D(p["fees"])),"after_fees":float(D(p["after"])),
            "execution":0.0,"funding":float(D(p["funding"])),"net":float(D(p["net"])),
            "gross_dd":float(D(p["closed_dd"]["gross"])),"fee_dd":float(D(p["closed_dd"]["fee"])),
            "net_dd":float(D(p["closed_dd"]["net"])),"net_dd_pct":float(D(p["closed_dd"]["net"])/SEED),
        })
    author_residual=D("7517.944108817996")-(D("8584.824")-D("326.802")-D("680.7770182"))
    assert ledger["BTCUSDT"]["hourly_close_fill_diagnostic"]["stat"]["fill_events"]==175
    assert ledger["BTCUSDT"]["hourly_close_fill_diagnostic"]["stat"]["gross"]!="8584.824"
    write(EVIDENCE,{
        "id":2326,
        "classification":"Chart-evidenced portable causal profile independently replayed. Original FMZ 370-minute host semantics and exact native fill ledger remain Pending.",
        "publisher":{
            "fmz_page":PAGE, "author_example_png":IMAGE,"archived_source_git_revision":"7853bb2bf262c4567ac238d3552d97f0e50cb801",
            "archived_repo_revision_page":CODE,"source_file_sha256":SOURCE_SHA,
            "instrument":"Futures_Binance BTC_USDT swap", "display_clock":"UTC+08 established by matching exact terminal close/OHLC",
            "start_local":"2023-11-14T00:00:00+08:00","end_local_exclusive":"2023-12-14T00:00:00+08:00",
            "chart_interval":"1h","stored_base_interval":"15m","saved_arguments":{"tim":"1440","sim":"370"},
            "replay_start_ms":START,"replay_end_ms_exclusive":STOP,"initial_usdt":"50000",
            "visible_lot_btc":"1","native_trade_event_count":175,"sim_closeout_pnl":"8584.824",
            "sim_open_position_pnl":"-326.802","sim_commission":"680.7770182",
            "sim_estimated_returns":"7517.944108817996","sim_display_max_drawdown_pct":"3.309",
            "sim_current_margin":"4170.3502",
            "unattributed_native_estimated_return_residual":str(author_residual),
            "recovered_native_gross_closed_trades_count":None,"recovered_native_commission_rate":None,
            "unresolved":"The archived default says 370m while the displayed green curve most closely tracks 1h closes. Explicit parameter overrides, the FMZ time merge, the native events ledger and the capital/account conventions needed to explain exact host metrics remain unknown."
        },
        "sources":data_manifest(),
        "artifacts_sha256":artifacts,
        "raster":raster,
        "strict_pine_compile_diagnostic":native["strict_original_compile_error"],
        "portable_profile":{
            "buy_and_sell":"Uses the author's active crossover/under and default candle-pattern expressions. The pattern checks can enter only while flat. Existing lots reverse solely on the opposite signal.",
            "requested_data":"Current UTC trading-day opening price and finalized current hourly close. Pine 1440m lookahead_on is applied solely to the already observed open. Eight independently truncated prefixes per market establish causal input and trade stability.",
            "fill_clock":"Signal at end of 1h bar. Modeled market execution at next archived 1h open, verified against aligned independent 5m archive opens. One fixed BTC lot as shown by the author; one fixed ETH unit is a transfer assumption. One warmup signal bar, prior UTC daily open available.",
            "execution_scope":"Single position, no pyramiding or forced flatten. 0bp extra slippage as baseline, with 1bp, 5bp, and 5-minute delay separately quantified. An OHLC open is a modeled execution price. The author did not publish a time-stamped order ledger, queue, latency, or slippage settings.",
            "margin_scope":"Initial 50,000 USDT. At every modeled hourly equity observation each account covers the entire open notional. No intrahour liquidation engine or exact native margin schedule is claimed.",
            "fee_configuration":"0.05% per transacted unit per side using Binance's documented regular-user taker example. Same-open reversals close one lot and open one lot. The 0.01% sensitivity is illustrative. Neither is claimed to be the author's exact rate.",
            "funding":"Signed native Binance historical rate × published mark × opposite position sign. An exact nominal tie applies to the position already held. Exchange funding at t+1ms applies after a nominal t fill. Delayed 5-minute fills occur after the hourly funding event. Fee and funding cash are independently rebuilt from native replay fills.",
            "funding_api":"https://developers.binance.com/docs/derivatives/usds-margined-futures/market-data/rest-api/Get-Funding-Rate-History",
            "fee_source":"https://www.binance.com/en-AU/support/faq/detail/360033544231",
            "pine_strategy_orders":"https://www.tradingview.com/pine-script-docs/concepts/strategies/",
            "drawdown":"Closed-trade max peak-to-trough drop, with 50,000 USDT starting equity included. Reportable percent is the amount divided by that starting equity. Hourly mark-to-market max drop and final open lot are recorded separately.",
            "original_testing_scope":"Native 175 trade events and gross 8584.824 occur in the author screenshot. The same-hour-close local diagnostic also has 175 lot-fill events but different P&L and forces an unsupported final-bar immediate fill, so carries no workbook score. Literal confirmed/projected 370m tests are distinct signal-clock witnesses and excluded from scored rows."
        },
        "results":primary,"sensitivity":sensitivity,
    })
    coverage=[[2326,"Tested · chart-clock breakout replay",
        "FMZ chart corroborates a UTC daily open and approximately hourly close, but the original 370m host path remains unresolved. Independently matched 183 closed BTC/ETH reversals with modeled next-open fills, 0.05% taker fee and official funding. One remaining lot per market is marked separately. BTC changes sign at 5bp additional slippage."
    ]]
    write(COMPACT,{
        "classification":"Portable causal chart-clock score only. Original 370m FMZ host remains Pending.",
        "coverage":coverage,"results":primary,"source_report":EVIDENCE,
        "source_report_sha256":digest(ROOT/EVIDENCE),"verifier":"assemble_fmz2326_report_r87.py",
    })
    for row in primary:
        print(row["market"],row["trades"],row["gross_wins"],row["net_wins"],row["net"],row["net_dd"])
    print("EVIDENCE",digest(ROOT/EVIDENCE),"COMPANION",digest(ROOT/COMPACT))

if __name__=="__main__":
    main()
