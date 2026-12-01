"""Seal public upstream, exact TradingView input, and unresolved crypto clock evidence."""
from datetime import UTC, datetime
from decimal import Decimal as D
import json
import os
from pathlib import Path
import re
import sys

sys.dont_write_bytecode=True
from recover_pcc_clock_r90 import ROOT, digest, write

CBOE_DIR=Path(os.environ.get("FMZ4699_CBOE_HTML","E:/coding/code/.pine-research/round12/magnifier-next/PCC-4699"))
CBOE_URL="https://www.cboe.com/markets/us/options/market-statistics/daily/?dt="
OUT="fmz-native-round90-4699-provider-evidence.json"
SRC="https://pine-facade.tradingview.com/pine-facade/get/PUB%3B323df757705f41cb8a54879188ad89f6/1.0?no_4xx=true"

def ratio_data(bars):
    publication_dates=[]
    for row in bars:
        stamp=row[0]
        day=datetime.fromtimestamp(stamp,UTC).date().isoformat()
        p=CBOE_DIR/f"{day}.html"
        data=p.read_text(encoding="utf8")
        assert r'selectedDate\":\"'+day in data
        c=D(re.search(r'TOTAL PUT/CALL RATIO</td><td[^>]*>([.0-9]+)',data)[1])
        value=D(row[-1])
        publication_dates.append({
            "date_utc":day,"tradingview_start_utc":stamp,"tradingview_ohlc":row[1:],
            "tradingview_close":value,"cboe_published_ratio":c,"exact_provider_minus_cboe":value-c,
            "tradingview_to_rounded_2dp":value.quantize(D(".01")),
            "cboe_selected_date_url":CBOE_URL+day,"cboe_snapshot_sha256":digest(p),
        })
    return publication_dates

def read(name):
    return json.loads((ROOT/name).read_bytes())

def main():
    witness=read("r90-4699-publisher-clock.json")
    assert witness["same_pine_body_in_fmz"]
    assert witness["author_market"]=="NASDAQ:NDX" and witness["author_chart_interval"]=="30"
    assert witness["author_closed_equity_index_trades_context_only"]==243 and witness["author_fills_context_only"]==486
    pcc=witness["pcc_public_snapshots"]
    earlier=pcc["Y3Z6UgAj"]
    later=pcc["5NhTLviu"]
    early_rows=earlier["scope_observations"]
    all_rows=later["scope_observations"]
    assert len(all_rows)==24 and len(early_rows)==7
    assert [(r[0],r[-1]) for r in early_rows]==[(r[0],r[-1]) for r in all_rows[:7]]
    assert sum(a==b for a,b in zip(early_rows,all_rows[:7],strict=True))==6
    daily=ratio_data(all_rows)
    anchor=next(x for x in daily if x["date_utc"]=="2023-10-04")
    assert anchor["cboe_published_ratio"]==D("1.59") and anchor["tradingview_close"]==D("1.639093")
    stats=witness["historical_merge_cases"]
    d={k:{"all":v["n"],"matching":v["close"],"max_abs":v["max_abs"]} for k,v in stats.items()}
    alias=[k for k,v in stats.items() if v["n"]==v["close"]]
    assert d["0:False"]["matching"]<=1 and d["60:False"]["matching"]==d["600:False"]["matching"]==2878
    assert d["1440:False"]["matching"]<10
    refs={
        "fmz_btc_publisher":"https://www.fmz.com/strategy/430668",
        "fmz_btc_chart":"https://www.fmz.com/upload/asset/124add98502a6f7844f.png",
        "upstream_ndx_author":"https://www.tradingview.com/script/EmtrWuhL/",
        "author_exact_public_source":SRC,
        "pcc_market_definition":"https://www.tradingview.com/symbols/USI-PCC/",
        "exact_pcc_history_snapshot":"https://www.tradingview.com/chart/PCC/5NhTLviu-Extreme-complacency-is-a-major-warning/",
        "earliest_exact_october_4_public_witness":"https://www.tradingview.com/chart/PCC/Y3Z6UgAj-Extreme-Panic-in-Put-Call-Ratio-Bottom-in-Equities-soon/",
        "old_pcc_snapshot":"https://www.tradingview.com/chart/PCC/v4CxzgBw-PCC-QQQ-PUT-TO-CALL-RATIO-MARKET-BOTTOM-NEARING/",
        "cboe_october_4_exchange_report":CBOE_URL+"2023-10-04",
    }
    hashes={f:digest(ROOT/f) for f in (
        "source-4699.md","tradingview-author.html","tradingview-author.pine","tradingview-source-response.json",
        "pcc-idea-5NhTLviu.html","pcc-idea-Y3Z6UgAj.html","pcc-idea-v4CxzgBw.html",
        "recover_pcc_clock_r90.py","assemble_4699_provider_evidence_r90.py","r90-4699-publisher-clock.json",
    )}
    coverage=[[4699,"Pending · exact USI:PCC values, crypto release clock unresolved",
        "Recovered all 24 October input provider days from a dated TradingView archive. Each archived Cboe table remains a separate data source. The upstream NDX simulator matches 2,878 indicator points with late same-day release or next-session visibility, leaving 24/7 historical crypto availability and the FMZ closed ledger unresolved. There are no scored BTC or ETH rows."
    ]]
    out={
        "id":4699,"coverage":coverage,"results":[],
        "classification":"Exact archived source/provider values with historical clock bounds. BTC/ETH score requires a dated 24/7 availability or matched complete crypto execution witness.",
        "source_urls":refs,"sha256":hashes,
        "author_study":{
            "market":witness["author_market"],"chart_resolution_minutes":30,"published_utc":witness["author_date"],
            "initial_order_configuration_market_scope":"NDX/SPX author context; the saved chart is Nasdaq-100.",
            "native_index_fill_events":486,"native_index_closed_trades":243,"crypto_score_included":False,
            "source_lineage":"Exact public v1.0 compiled body matches the FMZ script after stripping only its saved backtest header and line endings."
        },
        "exact_underlying_data":{
            "source_symbol":"USI:PCC","exchange_clock":"America/New_York 09:30–16:00",
            "same_day_candle_timestamp_depicts":"TradingView daily candle opens at 09:30 local. The timestamp denotes the source session and does not record close publication.",
            "most_recent_snapshot_capture":later["created_at"],"contemporaneous_snapshot_capture":earlier["created_at"],
            "contemporaneous_overlap_days":len(early_rows),"all_daily_closes_and_timestamps_same_on_overlap":True,"all_ohlc_same_days":6,"october_4_intraday_ohlc_revised_earlier":early_rows[-1],"october_4_intraday_ohlc_revised_later":all_rows[6],
            "different_exact_values":sum(r["exact_provider_minus_cboe"]!=0 for r in daily),
            "different_even_after_normalized_two_decimals":sum(r["tradingview_to_rounded_2dp"]!=r["cboe_published_ratio"] for r in daily),
            "october_2023_daily":daily,
            "october4_observed_public_later_bound_utc":earlier["created_at"],
        },
        "published_upstream_clock_model":{
            "sample_days":"2021-08 to 2022-06 on 30-minute NDX original author chart",
            "actual_rolling_points":witness["author_plot_bars"],"complete_rolling_window_points":2878,
            "timing_granularity_limits":"A 60 to 600 minute delay after nominal 16:00 New York close fits exactly because the stock index chart is no longer printing. Earlier same-session candidates and full 24-hour delays fail. The source-day open timestamp cannot serve as the historic daily value availability time.",
            "compatible_tested_phase_labels":alias,"tests":d,
            "fmz_crypto_clock_status":"The 2021–22 stock receiver cannot disambiguate actual feed release and delivery times on a continuously traded 2023 crypto receiver. Original FMZ screenshot covers BTC only. No ETH hosted report was recovered."
        }
    }
    write(OUT,out)
    print("Provider sessions",len(daily),"different to 2dp",out["exact_underlying_data"]["different_even_after_normalized_two_decimals"],
          "upstream points",d["60:False"]["matching"],"sha256",digest(ROOT/OUT),flush=True)
if __name__=="__main__":
    main()
