import csv
from collections import Counter
from datetime import date, datetime, time, timedelta
from decimal import Decimal as D, ROUND_DOWN
import hashlib
import io
import json
from pathlib import Path
import re
from zipfile import ZipFile

from bs4 import BeautifulSoup
from PIL import Image

from proxy2248 import START, END, NY, ROOT, daily_csv, gates, hourly_csv, merged

SRC="214b356a2221021f5c4f85087c5c75c81384a8f7313a7d5fc49004d9426e1d0c"
IMAGE="d6baf588c45b9cabf207da7918c347fbac669f8a6cd8453a6cee66753e05d7fd"
NAME="fmz-native-round92-2248-usoil-clock.json"
ARCHIVE="https://data.binance.vision/data/futures/um/monthly"
EIA_URL="https://www.eia.gov/dnav/pet/hist/RCLC1D.htm"
WTI_URL="https://trading-commodity.com/download/cl/"
ENTRY=D("36866.899")
MARGIN=D("3686.6899")
FEE=D("3.6866899")
OPENPNL=D("1422.499")
ESTIMATE=D("1439.9465296159979")
FIXED_MARGIN=D("50000")
M1=60000
M3=180000
RAW_SOURCE="https://raw.githubusercontent.com/fmzquant/strategies/7853bb2bf262c4567ac238d3552d97f0e50cb801/%E5%8F%8C%E8%BD%A8%E7%B3%BB%E7%BB%9F%E5%8A%A8%E9%87%8F%E4%BA%A4%E6%98%93%E7%AD%96%E7%95%A5Dual-track-System-Momentum-Trading-Strategy.md"


def epoch(t):
    return int(t.timestamp()*1000)


def fmt(t):
    return datetime.fromtimestamp(t/1000,START.tzinfo).isoformat()


def sha(name):
    with (ROOT/name).open("rb") as inp:
        return hashlib.file_digest(inp,"sha256").hexdigest()


def source_rules():
    assert sha("source2248.md")==SRC and sha("publisher2248.png")==IMAGE
    content=(ROOT/"source2248.md").read_text(encoding="utf-8")
    exact=re.search(r"\x60{3} pinescript\s+([\s\S]+?)\n\x60{3}",content)[1]
    assert re.findall(r"security\('USOIL', '(D|240)'",exact)==["D","240"]
    assert "lookahead" not in exact and "pyramiding=0" in exact and "initial_capital=100000" in exact
    assert "start: 2023-11-14 00:00:00" in exact and "end: 2023-11-15 10:00:00" in exact
    assert "period: 3m" in exact and "basePeriod: 1m" in exact
    assert "buy_trade = input(title='Perform buy trading?', type=bool, defval=true)" in exact
    assert "sel_trade = input(title='Perform sell trading?', type=bool, defval=true)" in exact
    assert "sel_close = not buy_trade and daily_trigger and h4_trigger" in exact
    assert "buy_close = not sel_trade and not daily_trigger and not h4_trigger" in exact
    assert "qty=trade_size" in exact and "type=float, defval=1)" in exact
    assert "=>\n    _macd = ema(_src, _fast) - ema(_src, _slow)\n    _signal = sma(_macd, _signal_smooth)" in exact
    assert "sma(stoch(_rsi, _rsi, _rsi, _stoch_length), _smooth)" in exact
    return {"source_strategy_declared_capital":100000,"publisher_interface_initial_assets":50000,
            "entry_fixed_qty":1,"position_stacking":False,
            "named_reference":"USOIL","reference_exchange_prefix_present":False,
            "order_duration_dependence":"Default buy=true and sell=true disable explicit close calls. A change of position then requires a valid opposite entry/reversal. Mixed trend gates hold existing exposure. The archived functions compare levels rather than testing a one-bar crossover.",
            "version_2_historical_clock":"Unshifted security expressions admit lookahead in default Pine v2, as documented by FMZ and TradingView. Historical open-time availability is modeled as a diagnostic only."}


def readzip(name):
    p=ROOT/name
    expected=p.with_suffix(".zip.CHECKSUM").read_text().split()[0]
    assert sha(name)==expected
    with ZipFile(p) as z:
        return [r for r in csv.reader(io.TextIOWrapper(z.open(z.namelist()[0]))) if r[0].isdigit()]


def charts(symbol,kind=""):
    filename=f"{kind}{symbol}-1m-2023-11.zip"
    trade={int(r[0]):tuple(map(D,r[1:6])) for r in readzip(filename)}
    t0=epoch(START);t1=epoch(END)
    assert all(t in trade for t in range(t0,t1,M1))
    ohlcv={}
    for t in range(t0,t1,M3):
        m=[trade[t],trade[t+M1],trade[t+2*M1]]
        ohlcv[t]=(m[0][0],max(x[1] for x in m),min(x[2] for x in m),m[-1][3],sum(x[4] for x in m))
    return ohlcv,trade


def raster():
    im=Image.open(ROOT/"publisher2248.png").convert("RGB")
    assert im.size==(1750,1899)
    tick=(29,128,226,325,423,522,621,719,818,916,1015,1113,1212,1311,1409,1508,1606,1705)
    assert tuple(x for x in range(25,1707) if im.getpixel((x,1807))==(204,214,235))==tick
    short=(245,133,160)
    cold=im.getpixel((28,1700))!=short
    pink=[x for x in range(25,1707) if im.getpixel((x,1700))==short]
    assert cold and pink==list(range(31,1701))
    return {"two_hour_tick_pixels":tick,"short_strip_first_pixel":min(pink),"short_strip_last_pixel":max(pink),
            "sequential_short_pixels":len(pink),"pixel_scan_y":1700}


def publisher_match():
    gfx=raster()
    chart,trade=charts("BTCUSDT")
    _,mark=charts("BTCUSDT","mark-")
    t0=epoch(START)
    t1=epoch(END)
    raw_funding={int(r[0]):D(r[2]) for r in readzip("BTCUSDT-fundingRate-2023-11.zip")}
    active=t0+M3
    assert chart[active][0]==D("36866.90") and chart[active][0]-D(".001")==ENTRY
    assert MARGIN==ENTRY*D(".10") and FEE==ENTRY*D(".0001")
    terminal=chart[t1-M3]
    assert terminal[:4]==tuple(map(D,("35492.9","35509.1","35437.7","35444.4")))
    assert ENTRY-terminal[3]==OPENPNL
    rates=[]
    for ts,r in raw_funding.items():
        if active<ts<t1:
            price=mark[ts//M1*M1][0]
            credit=price*r
            rates.append({"utc":fmt(ts),"ratio":r,"mark_first_complete_minute_open":price,"short_credit":credit})
    assert len(rates)==4
    public_cash=sum(v["short_credit"] for v in rates)
    native_cash=ESTIMATE-OPENPNL+FEE
    difference=public_cash-native_cash
    assert abs(difference)<D(".008")
    free=FIXED_MARGIN-MARGIN-FEE+native_cash
    assert free.quantize(D(".1"),rounding=ROUND_DOWN)==D("46330.7")
    return {"published_seed":50000,"published_execution_events":1,"published_closeout_trades":0,
            "entry_signal_chart_open_utc":fmt(t0),"earliest_next_open_fill_utc":fmt(active),
            "fill_base_size":1,"fill_side":"sell/open short","published_margin_usdt":MARGIN,"entry_price_usdt":ENTRY,
            "min_base_data_bars":len(chart),"published_commission_usdt":FEE,"published_estimated_return_usdt":ESTIMATE,
            "published_closed_pnl_usdt":D(0),"published_open_pnl_usdt":OPENPNL,"published_marked_dd_pct":"1.046",
            "terminal_chart_ohlcv_trade_archive":terminal,"display_rounding_volume_tolerance":terminal[4]-D("679.79"),
            "terminal_chart_utc":fmt(t1-M3),"terminal_trade_close":terminal[3],
            "terminal_official_mark_close":mark[t1-M1][3],"funding":rates,
            "public_funding_estimate":public_cash,"chart_implied_native_funding":native_cash,"funding_residual":difference,
            "estimated_return_with_public_funding_on_native_price_basis":OPENPNL-FEE+public_cash,
            "native_status_free_usdt_before_truncation":free,"matched_native_position_raster":gfx}


def daily_eia(path):
    html=BeautifulSoup(path.read_bytes(),"html.parser")
    data={}
    for tr in html.select("tr"):
        cols=[x.get_text(" ",strip=True) for x in tr.select("td")]
        if len(cols)!=6:continue
        m=re.match(r"^(\d{4}) ([A-Za-z]{3})-\s*(\d+) to ",cols[0])
        if not m:continue
        first=datetime.strptime(" ".join(m.groups()),"%Y %b %d").date()
        if not date(2020,1,1)<=first<=date(2023,11,16):continue
        for i,value in enumerate(cols[1:]):
            if not value or value in ("NA","--","-"):continue
            day=first+timedelta(days=i); assert day not in data
            data[day]=D(value)
    assert len(data)>900
    return data


def oil_comparison():
    assert sha("wti-60m.csv")=="6ff789436dd8e167a984a14f57ffb38a4fff7d582d7c051d81c37ff20cf740ca"
    d1file=ROOT/"wti-daily.csv"
    raw=daily_csv(d1file)
    d1=gates(raw)
    d1_eia=daily_eia(ROOT/"eia-wti.html")
    regulators=[]
    for day in (date(2023,11,10),date(2023,11,13),date(2023,11,14),date(2023,11,15)):
        on=[r for r in d1 if r[1].astimezone(NY).date()==day]
        assert len(on)==1 and on[0][2]==d1_eia[day]
        regulators.append({"trade_day":day.isoformat(),"eia_settlement":d1_eia[day],"downloaded_CL_close":on[0][2]})
    sensitivity=[]
    for offset in (0,1,2,3):
        h4=gates(hourly_csv(ROOT/"wti-60m.csv",offset))
        for model,clk in (("completed only",1),("v2-style early publish",0)):
            rows,orders=merged(d1,h4,clk,clk)
            assert len(rows)==680 and all(not d for _,d,_,_,_ in rows)
            assert len(orders)==1 and orders[0][1]==-1 and orders[0][0]>START+timedelta(hours=8)
            t,side,dclose,hclose=orders[0]
            delay=(t-START-timedelta(minutes=3)).total_seconds()/60
            sensitivity.append({"hourly_four_hour_start_ny_mod_4":offset,"availability":model,
                                "first_signal_daily":rows[0][1],"first_signal_four_hour":rows[0][2],
                                "completed_bar_rows_with_both_down":sum((not d and not h) for _,d,h,_,_ in rows),
                                "orders":len(orders),"unsettled":1,"closed":0,"next_three_minute_open_utc":t.isoformat(),
                                "daily_source_close_utc":dclose.isoformat(),"h4_source_close_utc":hclose.isoformat(),
                                "entry_delay_vs_author_receipt_minutes":delay})
            if clk==1:
                assert all(d_end<=t and h_end<=t for t,_,_,d_end,h_end in rows)
                # Remove every future H4 bar from the early prefix and preserve all already confirmed rows.
                prior=START+timedelta(hours=12)
                complete=[r for r in h4 if r[1]<=prior]
                mask=[r for r in rows if r[0]<=prior]
                cropped=[r for r in merged(d1,complete,1,1)[0] if r[0]<=prior]
                assert mask==cropped
    return {"source_page":WTI_URL,"hourly_input_sha256":sha("wti-60m.csv"),"daily_input_sha256":sha("wti-daily.csv"),
            "eia_daily_input_sha256":sha("eia-wti.html"),"historical_eia_crosschecks":regulators,
            "market":"Independent NYMEX continuous front-month CL downloaded in New York exchange time.",
            "signal_runs":sensitivity,
            "notes":"Other-market sensitivity only. Daily close runs with an assumed 17:00 New York visibility mark and business date carry; compare independent lock-step bar opens versus closes for 4h. Dollar snapshot match does not equate NYMEX CL to the unqualified native FMZ USOIL series. All eight clock variants retain an open short with an entry materially later than the publisher."}


def main():
    source=source_rules()
    native=publisher_match()
    proxy=oil_comparison()
    archive={}
    for sym in ("BTCUSDT","ETHUSDT"):
        chart,_=charts(sym)
        assert len(chart)==680
        for kind in ("klines","markPriceKlines","fundingRate"):
            t="fundingRate" if kind=="fundingRate" else "1m"
            suffix=f"{sym}-{t}-2023-11.zip"
            local=("mark-" if kind=="markPriceKlines" else "")+suffix
            url=f"{ARCHIVE}/{kind}/{sym}/"+("1m/" if t=="1m" else "")+suffix
            archive[local]={"url":url,"sha256":sha(local)}
    report={
        "id":2248,"source_sha256":SRC,"publisher_screenshot_sha256":IMAGE,
        "sources":{"canonical_public_source":RAW_SOURCE,"publisher":"https://www.fmz.com/strategy/432892",
                   "publisher_image":"https://www.fmz.com/upload/asset/14d89ebcb1837aa119c.png",
                   "possible_author_same_family_UGAZ":"https://www.tradingview.com/script/xSCahcKw-RS-Khizon-UGAZ-Strategy-V0/",
                   "same_family_public_DWTI_listing":"https://es.tradingview.com/scripts/stochastic/page-4/?script_type=strategies&sort=recent",
                   "tradingview_current_unqualified_symbol":"https://www.tradingview.com/symbols/USOIL/",
                   "fxcm_specific_futures_CFD":"https://www.fxcm.com/eu/help/commodities-usoil/",
                   "fmz_v2_default_clock":"https://www.fmz.com/doc/9293",
                   "tradingview_v2_default_clock":"https://www.tradingview.com/pine-script-docs/concepts/other-timeframes-and-data/",
                   "EIA_official_nearby_settlement_comparison":EIA_URL,
                   "independent_CL_proxy_public_download":WTI_URL},
        "source_rules":source,"native_btc_publisher_match":native,"independent_wti_only_gate_diagnostic":proxy,
        "verified_market_archives":archive,
        "source_limitations":[
            "The saved FMZ backtest names only Binance BTC execution, while both USOIL signals request an unqualified symbol. The publisher's price and account plots do not print its oil provider, exact session, candle snapshot, or warmup. Current TradingView labels USOIL as TVC derived data. The FXCM contract rolls and expires, so ticker similarity alone cannot resolve original FMZ routing.",
            "The dated publisher receipt lacks a completed trade. Its entry, terminal mark on traded candles, one executed leg, fees, exposure strip and most return components are independently constrained. This sets a native BTC open-position witness.",
            "The independent WTI benchmark suppresses the historical initial short under every tested clock. No tested scope admits a closed source-verified performance row for BTC or ETH. The original broker series, session mapping and a complete causal order lifecycle remain needed for a scored result."
        ],
        "artifacts_sha256":{n:sha(n) for n in ("fetch2248.py","proxy2248.py","verify2248.py","reproduce2248.md")},
        "coverage":[[2248,"Pending · verified publisher BTC open short and source oil clock mismatch",
                     "Exact first BTC next-open fill, one-event open-position chart, terminal OHLC, fees and four signed exchange funding receipts were reconciled. A free, independent dated NYMEX hourly substitute enters too late under every tested 4h alignment and clock. Host USOIL provenance and settled lifecycle remain unverified."]],
        "results":[],
    }
    path=ROOT/NAME
    path.write_text(json.dumps(report,ensure_ascii=False,indent=2,default=str)+"\n",encoding="utf-8",newline="\n")
    print("NATIVE",native["earliest_next_open_fill_utc"],native["entry_price_usdt"],"funding difference",native["funding_residual"])
    print("PROXY",[(x["hourly_four_hour_start_ny_mod_4"],x["availability"],x["next_three_minute_open_utc"])
                   for x in proxy["signal_runs"]])
    print("REPORT",sha(NAME))


if __name__=="__main__":
    main()
