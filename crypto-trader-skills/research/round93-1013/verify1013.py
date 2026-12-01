from bisect import bisect_right
from collections import Counter, defaultdict
import csv
from datetime import UTC, date, datetime, time, timedelta
from decimal import Decimal as D
import hashlib
import io
import json
from pathlib import Path
import re
from urllib.parse import urlencode
from zipfile import ZipFile
from zoneinfo import ZoneInfo

from bs4 import BeautifulSoup

ROOT=Path(__file__).resolve().parent
NY=ZoneInfo("America/New_York")
DAY=timedelta(days=1)
HOUR=timedelta(hours=1)
M15=900000
SEED=D("50000")
COST=D(".0005")
SLIP=D(".0002")
START=datetime(2023,8,12,tzinfo=UTC)
END=datetime(2023,9,11,tzinfo=UTC)
SOURCE="https://raw.githubusercontent.com/fmzquant/strategies/7853bb2bf262c4567ac238d3552d97f0e50cb801/Trading-Strategy-Following-Dual-Timeframe-Trends.md"
SOURCE_SHA="368304b010df2a54a5dc8af6a7c238af568fd3221d459cd78cb143cffaf42219"
NAME="fmz-native-round93-1013-oil-context.json"
ARCHIVE="https://data.binance.vision/data/futures/um/monthly"


def save(name,data):
    (ROOT/name).write_text(json.dumps(data,ensure_ascii=False,indent=2,default=str)+"\n",encoding="utf-8",newline="\n")


def sha(name):
    with (ROOT/name).open("rb") as r:
        return hashlib.file_digest(r,"sha256").hexdigest()


def ts(d):
    return int(d.timestamp()*1000)


def iso(t):
    return datetime.fromtimestamp(t/1000,UTC).isoformat()


def readsource():
    assert sha("source1013.md")==SOURCE_SHA
    text=(ROOT/"source1013.md").read_text("utf-8")
    block=re.search(r"\x60{3} pinescript\s+([\s\S]+?)\n\x60{3}",text)[1]
    lines=[line.strip() for line in block.splitlines() if not line.lstrip().startswith("//")]
    assert "trade_size = 10000" in lines and sum("trade_size" in v for v in lines)==1
    assert re.findall(r"security\('USOIL', '(D|240)'",block)==["D","240"]
    assert not any(line.startswith("strategy(") or "strategy.close" in line for line in lines)
    orders=[line for line in lines if line.startswith("strategy.entry")]
    assert orders==["strategy.entry('sel', long=false,  comment='sel', when=sel_open)",
                    "strategy.entry('buy', long=true,  comment='buy', when=buy_open)"]
    assert "sel_open = daily_trigger and h4_trigger" in lines
    assert "buy_open = not daily_trigger and not h4_trigger" in lines
    assert "srsi_smooth = input(title='SRSI Smoothing:',  defval=14)" in lines
    assert "srsi_signal_smooth = input(title='SRSI Signal Smoothing:',  defval=14)" in lines
    assert "period: 1h" in lines and "basePeriod: 15m" in lines and "lookahead" not in block
    return {"named_signal_market":"USOIL","provider_prefix":None,"native_strategy_declaration_in_comment":True,
            "fmz_declaration_requirement":"Optional per publisher tutorial and reference. The comment does not establish the original interface's cash, fees, quantity or stacking.",
            "unused_config_value_trade_size":10000,"qty_passed_to_strategy_entry":False,
            "calculation":"MACD(12,26) versus a 9-point SMA. Stoch RSI(14,14) uses 14-point SMA for K and then 14-point SMA for D.",
            "rules":{"both_true":"sell/open short","both_false":"buy/open long","mixed":"hold previous position"},
            "native_exit_calls":0,"reversal_is_only_scoped_close_path":True,"legacy_lookahead_omitted":True,
            "configuration":{"start":"2023-08-12 00:00:00","end":"2023-09-11 00:00:00","timezone":None,"venue":"Futures_Binance","quote":"BTC_USDT","period":"1h","base":"15m"},
            "notice":"The source executable direction is inverse to the FMZ prose. All diagnostics obey the active archived statements."}


def rolling_average(a,n):
    result=[]
    for i in range(len(a)):
        w=a[max(0,i+1-n):i+1]
        result.append(sum(w)/n if len(w)==n and None not in w else None)
    return result


def exponential(a,n):
    running=a[0]
    out=[]
    alpha=D(2)/(n+1)
    for x in a:
        running+=alpha*(x-running)
        out.append(running)
    return out


def strength(a,n):
    weights=[b-a for a,b in zip(a,a[1:])]
    up=[max(w,D(0)) for w in weights]
    dn=[max(-w,D(0)) for w in weights]
    g,l=sum(up[:n])/n,sum(dn[:n])/n
    out=[None]*n
    for i in range(n-1,len(up)):
        if i>=n:
            g=(g*(n-1)+up[i])/n
            l=(l*(n-1)+dn[i])/n
        out.append(100*g/(g+l) if g+l else None)
    return out


def signal(bars):
    data=[row[2] for row in bars]
    a=[x-y for x,y in zip(exponential(data,12),exponential(data,26),strict=True)]
    b=rolling_average(a,9)
    p=strength(data,14)
    z=[]
    for i,x in enumerate(p):
        w=p[max(0,i-13):i+1]
        if len(w)==14 and None not in w and max(w)>min(w):
            z.append((x-min(w))*100/(max(w)-min(w)))
        else:
            z.append(None)
    k=rolling_average(z,14)
    d=rolling_average(k,14)
    return [(ts(o),ts(c),a[i]>=b[i] and k[i]>=d[i] if b[i] is not None and d[i] is not None else None)
            for i,(o,c,_) in enumerate(bars)]


def raw_daily():
    dataset=list(csv.DictReader((ROOT/"wti-daily.csv").open(encoding="utf-8")))
    daily={}
    for row in dataset:
        day=date.fromisoformat(row["date"])
        if date(2020,1,1)<=day<=date(2023,9,12):
            v=D(row["close"])
            assert D(row["low"])<=v<=D(row["high"])
            daily[day]=v
    return daily


def eia_daily():
    data={}
    soup=BeautifulSoup((ROOT/"eia-wti.html").read_bytes(),"html.parser")
    for tr in soup.select("tr"):
        cols=[x.get_text(" ",strip=True) for x in tr.select("td")]
        if len(cols)!=6:continue
        m=re.match(r"^(\d{4}) ([a-zA-Z]{3})-\s*(\d+)\s+to\s+",cols[0])
        if not m:continue
        first=datetime.strptime(" ".join(m.groups()),"%Y %b %d").date()
        if date(2019,12,30)<=first<=date(2023,9,12):
            for i,value in enumerate(cols[1:]):
                day=first+i*DAY
                if value and value not in ("NA","-","--") and date(2020,1,1)<=day<=date(2023,9,12):
                    assert day not in data
                    data[day]=D(value)
    return data


def d1_bars(daily,end):
    return [(datetime.combine(d-DAY,time(18),NY).astimezone(UTC),
             datetime.combine(d,end,NY).astimezone(UTC),v) for d,v in sorted(daily.items())]


def h4_bars(phase):
    src=list(csv.DictReader((ROOT/"wti-60m.csv").open(encoding="utf8")))
    assert sha("wti-60m.csv")=="6ff789436dd8e167a984a14f57ffb38a4fff7d582d7c051d81c37ff20cf740ca"
    tapes=defaultdict(list)
    for row in src:
        opened=datetime.strptime(row["datetime_et"],"%Y-%m-%d %H:%M").replace(tzinfo=NY)
        if not date(2023,1,2)<=opened.date()<=date(2023,9,12):continue
        assert opened.hour!=17
        prior=opened.date() if opened.hour>=18 else opened.date()-DAY
        start=datetime.combine(prior,time(18),NY)
        end=datetime.combine(prior+DAY,time(17),NY)
        natural=opened-(opened.hour-phase)%4*HOUR
        group_start=max(start,natural)
        group_end=min(end,natural+4*HOUR)
        assert group_start<=opened<group_end
        tapes[(group_start.astimezone(UTC),group_end.astimezone(UTC))].append((opened,D(row["close"])))
    values=[(a,b,max(sequence)[1]) for (a,b),sequence in sorted(tapes.items())]
    assert all(a[1]<=b[0] for a,b in zip(values,values[1:]))
    return values


def stream_rows(daily,four,available,start,end):
    begin=ts(start)+3600000
    end=ts(end)
    idx=1 if available=="confirmed" else 0
    ds=[r[idx] for r in daily]
    hs=[r[idx] for r in four]
    out=[]
    for t in range(begin,end+1,3600000):
        day=daily[bisect_right(ds,t)-1]
        h4=four[bisect_right(hs,t)-1]
        assert day[2] is not None and h4[2] is not None
        if available=="confirmed":
            assert day[1]<=t and h4[1]<=t
        out.append((t,day[2],h4[2],day[1],h4[1]))
    return out


def reversals(rows,end):
    side=0
    out=[]
    for t,d,h,dclose,hclose in rows:
        if t>=ts(end):break
        target=-1 if d and h else 1 if not d and not h else 0
        if target and target!=side:
            out.append((t,target,dclose,hclose))
            side=target
    return out


def archive_rows(asset,label):
    data=[]
    receipts={}
    for month in ("2023-08","2023-09"):
        interval={"trade":"15m","mark":"1m","fund":"fundingRate"}[label]
        n=f"{asset}-{interval}-{month}.zip"
        v=("mark-" if label=="mark" else "")+n
        p=ROOT/v
        h=sha(v)
        assert h==p.with_suffix(".zip.CHECKSUM").read_text().split()[0]
        with ZipFile(p) as z:
            data.extend(r for r in csv.reader(io.TextIOWrapper(z.open(z.namelist()[0]))) if r[0].isdigit())
        cat={"trade":"klines","mark":"markPriceKlines","fund":"fundingRate"}[label]
        url=f"{ARCHIVE}/{cat}/{asset}/"+("" if label=="fund" else interval+"/")+n
        receipts[v]={"sha256":h,"url":url}
    return data,receipts


def market(asset):
    t,tr=archive_rows(asset,"trade")
    f,fr=archive_rows(asset,"fund")
    m,mr=archive_rows(asset,"mark")
    bars={int(r[0]):tuple(map(D,r[1:6])) for r in t}
    assert all(k in bars for k in range(ts(START-8*HOUR),ts(END),M15))
    return {"archive":tr|fr|mr,"bars":bars,"mark":{int(r[0]):(D(r[1]),D(r[4])) for r in m},
            "funding":{int(r[0]):D(r[2]) for r in f}}


def book(orders,mkt,end):
    candles=mkt["bars"]
    mark=mkt["mark"]
    rates=mkt["funding"]
    tx=[]
    for entry,exit in zip(orders,orders[1:]):
        t,side,*_=entry
        c,reverse,*_=exit
        assert reverse==-side
        entry_px=candles[t][0]*(1+side*SLIP)
        exit_px=candles[c][0]*(1+reverse*SLIP)
        fee=COST*(entry_px+exit_px)
        cash=[(iso(k),-side*rate*mark[k//60000*60000][0]) for k,rate in rates.items() if t<k<=c]
        cf=sum((a[1] for a in cash),D(0))
        gross=side*(exit_px-entry_px)
        tx.append({"entry_time":iso(t),"exit_time":iso(c),"position":side,"base_units":1,"entry_price":entry_px,
                   "exit_price":exit_px,"gross":gross,"fee":fee,"after_fees":gross-fee,"funding":cf,
                   "net":gross-fee+cf,"funding_receipts":cash})
    tail={}
    if orders:
        t,side,*_=orders[-1]
        px=candles[t][0]*(1+side*SLIP)
        fund=sum((-side*rate*mark[k//60000*60000][0] for k,rate in rates.items() if t<k<ts(end)),D(0))
        last_mark=mark[ts(end)-60000][1]
        tail={"entry_time":iso(t),"direction":side,"entry":px,"base_units":1,"terminal_mark":last_mark,"fee_paid":px*COST,"funding":fund,
              "marked_net_open":side*(last_mark-px)-px*COST+fund}
    metrics={}
    for key in ("gross","after_fees","net"):
        balance=high=SEED
        draw=D(0)
        for row in tx:
            balance+=row[key]
            high=max(high,balance)
            draw=max(draw,high-balance)
        metrics[key]={"pnl":balance-SEED,"wins":sum(x[key]>0 for x in tx),"drawdown_usdt":draw}
    return {"closed":len(tx),"unsettled":int(bool(tail)),"fees":sum((x["fee"] for x in tx),D(0)),
            "funding":sum((x["funding"] for x in tx),D(0)),"ledger":tx,"metrics":metrics,
            "open_terminal":tail,"scope":"Source gates on an explicit CL proxy; one unit under a declared fixture; no native or campaign performance score."}


def study(inputs,wti,regulator):
    rows=[]
    for phase in range(4):
        ht=signal(h4_bars(phase))
        for display_offset in (0,8):
            start=START-display_offset*HOUR
            end=END-display_offset*HOUR
            da=signal(d1_bars(wti,time(17)))
            history=signal(d1_bars(regulator,time(14,30)))
            for timing in ("confirmed","legacy lookahead"):
                upstream=stream_rows(da,ht,timing,start,end)
                tx=reversals(upstream,end)
                feed_sens=reversals(stream_rows(history,ht,timing,start,end),end)
                if timing=="confirmed":
                    clip=start+10*DAY
                    assert upstream[:240]==stream_rows(
                        [r for r in da if r[1]<=ts(clip)],[r for r in ht if r[1]<=ts(clip)],
                        timing,start,clip)
                assert len(upstream)==720
                ledgers={k:book(tx,v,end) for k,v in inputs.items()}
                states=Counter((str(d)+" "+str(h)) for _,d,h,_,_ in upstream)
                rows.append({"ny_h4_start_modulo4":phase,"assumed_publisher_display_utc_offset":display_offset,
                             "timing":timing,"downloaded_daily_close_confirm_NY":"17:00",
                             "settlement_proxy_visibility_assumption_NY":"14:30",
                             "exposure_path": [(iso(t),b,iso(d),iso(h)) for t,b,d,h in tx],
                             "regulator_settlement_sensitivity_path":[(iso(t),b,iso(d),iso(h)) for t,b,d,h in feed_sens],
                             "input_pair_gate_counts":dict(states),"proxy_crypto_ledgers":ledgers})
    return rows


def native_control():
    common={"detail":"true","round":"true","event":"feed","eid":"Futures_Binance","period":14400000,
            "from":1691769600,"to":1694390400,"feeder":"local","depth":5,"trades":0,"custom":0}
    baseline=json.loads((ROOT/"native-control-BTC_USDT.swap.json").read_bytes())
    oil=(ROOT/"native-control-USOIL.json").read_bytes()
    assert baseline["detail"]["symbol"]=="BTC_USDT.swap" and len(baseline["data"])>=180
    assert oil.strip()==b"Futures_Binance.USOIL not invalid"
    return {
        "as_documented_pair_objects":{s:"https://q.fmz.com/data/history?"+urlencode({**common,"symbol":s})
                                      for s in ("BTC_USDT.swap","USOIL")},
        "btc_control_http_status":200,"btc_control_bar_count":len(baseline["data"]),
        "btc_control_response_sha256":sha("native-control-BTC_USDT.swap.json"),
        "usoil_requested_on_saved_binance_host_http_status":500,"usoil_error":oil.decode().strip(),
        "usoil_response_sha256":sha("native-control-USOIL.json"),
        "scope":"Present first-party public market-data response on the saved exchange ID. This neither tests the private Pine host nor determines which provider an older unqualified symbol resolved to.",
    }


def main():
    policy=readsource()
    daily=raw_daily()
    eia=eia_daily()
    test_days=[d for d in sorted(daily) if d in eia and date(2023,8,12)<=d<=date(2023,9,11)]
    differing=[(d.isoformat(),daily[d],eia[d]) for d in test_days if daily[d]!=eia[d]]
    inputs={symbol:market(symbol) for symbol in ("BTCUSDT","ETHUSDT")}
    cases=study(inputs,daily,eia)
    summary=[]
    for rows in cases:
        ledgers=rows["proxy_crypto_ledgers"]
        assert len(rows["exposure_path"])==1 and rows["exposure_path"][0][1]==1
        assert all(a["closed"]==0 and a["unsettled"]==1 for a in ledgers.values())
        summary.append((rows["ny_h4_start_modulo4"],rows["assumed_publisher_display_utc_offset"],rows["timing"],
                        [(sym,r["closed"],r["metrics"]["net"]["pnl"]) for sym,r in ledgers.items()]))
    record={
        "id":1013,"source_sha256":SOURCE_SHA,
        "sources":{"pinned_source":SOURCE,"publisher":"https://www.fmz.com/strategy/426474",
                   "newly_verified_declaration_is_optional_in_fmz":"https://www.fmz.com/digest-topic/9637",
                   "fmz_position_and_clock_docs":"https://www.fmz.com/doc/9293",
                   "tradingview_reversal_rules":"https://www.tradingview.com/pine-script-docs/v3/essential/strategies/",
                   "tradingview_historical_v2_merge":"https://www.tradingview.com/pine-script-docs/concepts/other-timeframes-and-data/",
                   "related_TV_DWTI_script_listing":"https://es.tradingview.com/scripts/stochastic/page-4/?script_type=strategies&sort=recent",
                   "current_TVC_mapping":"https://www.tradingview.com/symbols/USOIL/",
                   "FXCM_futures_USOil_contract":"https://www.fxcm.com/eu/help/commodities-usoil/",
                   "NYMEX_CL_proxy":"https://trading-commodity.com/download/cl/",
                   "eia_settlement":"https://www.eia.gov/dnav/pet/hist/RCLC1D.htm"},
        "archived_source_behavior":policy,
        "native_evidence":{"publisher_has_no_attributable_position_or_fill_image":True,
                           "native_terminal_state":"No public output, order log, attested dates' timezone, or host symbol-resolution evidence.",
                           "original_market_execution_proven":False,
                           "status":"Unmeasured. The declaration requirement is resolved. The original oil feed and runtime inputs remain unverified.",
                           "current_fmz_public_connector_test":native_control()},
        "public_input_receipts":{"downloaded_hourly_wti_sha256":sha("wti-60m.csv"),"downloaded_daily_wti_sha256":sha("wti-daily.csv"),
                                "eia_capture_sha256":sha("eia-wti.html"),"matched_calendar_days_in_study":len(test_days),
                                "different_CL_daily_values":differing,"crypto":{k:v["archive"] for k,v in inputs.items()}},
        "proxy_backtest":{"model":"Public NYMEX CL continuous front-month oil gate. Current documented FMZ/Pine reversal semantics, meaning both gates true SHORT and both false LONG. Uses USDT one fixed crypto unit and no stacking as a disclosed fixture. Engineering diagnostics only.",
                          "calendar":"NY session starts 18:00 and ends 17:00; never merge adjacent sessions into a single 4h candle. Model both saved display clocks because the publication omits UTC offset. For each, test four NY H4 alignments and both causal and v2 historical timing. Historical early timing intentionally exposes future oil chart values and is diagnostic.",
                          "settlement_sensitivity":"Compare separate EIA near-month settlement prices under a timing assumption of 14:30 New York. Nothing is inferred about exact FMZ or FXCM price-session mapping.",
                          "executions":"Next hour open, witnessed first 15m price. 2 bps per leg slippage each direction included in gross; 5 bps simulated taker fee each leg. One-minute exchange mark and official signed funding booked to prior open position at exact boundary. Closed drawdown uses the 50000 USDT reference capital.",
                          "native_scope_limit":"No authorized public historical evidence of the named USOIL ticker's 2023 broker or runtime binding. Changing feeds or merge clocks changes yields, and these proxy results are not native performance.",
                          "clock_comparisons":cases,"summary":summary,
                          "measured_scope":"Every scenario produces a single open long on both markets and zero closed trades. Realized values of zero are cohort sums for an empty cohort, and win rate or closed drawdown cannot be inferred from them."},
        "artifacts_sha256":{n:sha(n) for n in ("fetch1013.py","verify1013.py","reproduce1013.md")},
        "coverage":[[1013,"Pending · FMZ declaration valid, USOIL provider and native fill record unresolved",
                      "Publisher documentation resolves the earlier missing-header concern. Exact code reverses the supplied prose and uses 14/14 smoothing. Sixteen CL-proxy clock and calendar variants produce one open long and zero closes on each crypto market. FMZ's currently public feed has no matching USOIL response on the saved Binance host. Original oil provider, interface settings and native orders are unverified."]],
        "results":[]
    }
    save(NAME,record)
    print("report",sha(NAME),"daily match",len(test_days)-len(differing),"of",len(test_days))
    print("proxy cases",len(summary),"closed legs",sum(row["proxy_crypto_ledgers"]["BTCUSDT"]["closed"] for row in cases))


if __name__=="__main__":
    main()
