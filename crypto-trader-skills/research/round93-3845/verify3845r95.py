from bisect import bisect_right
from collections import Counter, defaultdict
from datetime import UTC, date, datetime, time, timedelta
from decimal import Decimal as D
import csv
import hashlib
import io
import json
from pathlib import Path
from zipfile import ZipFile
import sys

ROOT=Path(__file__).resolve().parent
NG=ROOT.parent.parent/"round94"/"ng4021"
PRIOR=ROOT.parent.parent/"round88"/"ngas3845"
sys.dont_write_bytecode=True
sys.path.insert(0,str(NG))
from verify4021 import d1_bars, signal, ts, iso
sys.path.pop(0)
MIN=60_000
H=timedelta(hours=1)
DAY=timedelta(days=1)
NY=d1_bars.__globals__["NY"]
START=ts(datetime(2024,1,8,16,tzinfo=UTC))
END=ts(datetime(2024,1,15,16,tzinfo=UTC))
ARCHIVE="https://data.binance.vision/data/futures/um/monthly"
SEED=D("50000")
SLIP=D(".001")
FEE=D(".0001")
OUT="fmz-native-round95-3845-ngas-four-hour-and-valuation.json"


def sha(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f,"sha256").hexdigest()


def local(t):
    return datetime.fromtimestamp(t/1000,NY)


def day_inputs():
    globals_ = d1_bars.__globals__
    path=NG/"eia-ng.html"
    soup=globals_["BeautifulSoup"](path.read_bytes(),"html.parser")
    official={}
    for tr in soup.select("tr"):
        cols=[x.get_text(" ",strip=True) for x in tr.select("td")]
        if len(cols)!=6:
            continue
        m=globals_["re"].match(r"^(\d{4}) ([a-zA-Z]{3})-\s*(\d+)\s+to\s+",cols[0])
        if m:
            first=datetime.strptime(" ".join(m.groups()),"%Y %b %d").date()
            for k,value in enumerate(cols[1:]):
                day=first+DAY*k
                if date(2020,1,1)<=day<=date(2024,1,17) and value not in ("","NA","-","--"):
                    assert day not in official
                    official[day]=D(value)
    with (NG/"ng-daily.csv").open(encoding="utf-8") as f:
        raw={day:D(r["close"]) for r in csv.DictReader(f)
             if date(2020,1,1)<=(day:=date.fromisoformat(r["date"]))<=date(2024,1,17)}
    return {"nearby_ohlcv_17NY":d1_bars(raw,time(17)),
            "EIA_nearby_effective_1430NY":d1_bars(official,time(14,30)),
            "EIA_nearby_delayed_17NY":d1_bars(official,time(17))}


def intraday(phase,holiday):
    with (NG/"ng-60m.csv").open(encoding="utf-8") as f:
        raw=[]
        for r in csv.DictReader(f):
            t=datetime.strptime(r["datetime_et"],"%Y-%m-%d %H:%M").replace(tzinfo=NY)
            if t.date()<=date(2024,1,17):
                assert D(r["low"])<=D(r["close"])<=D(r["high"])
                raw.append((t,D(r["close"])))
    assert len({ts(t) for t,_ in raw})==len(raw)
    groups=defaultdict(list)
    halfday=date(2024,1,15)
    for t,p in raw:
        assert t.hour!=17
        session=t.date()+DAY if t.hour>=18 else t.date()
        lo=datetime.combine(session-DAY,time(18),NY)
        hi=datetime.combine(session,time(14,30) if holiday and session==halfday else time(17),NY)
        if t>=hi:
            continue
        anchor=t-(t.hour-phase)%4*H
        a,b=max(lo,anchor).astimezone(UTC),min(hi,anchor+4*H).astimezone(UTC)
        # A full one-hour candle starting 14:00 cannot establish its close by 14:30.
        if (t+H).astimezone(UTC)<=b:
            groups[a,b].append((t,p))
    assert groups
    ret=[(a,b,max(rows)[1]) for (a,b),rows in sorted(groups.items())]
    assert all(a[1]<=b[0] for a,b in zip(ret,ret[1:]))
    return ret


def states(daily,four,availability,times,cut=None):
    def admitted(records):
        return signal([row for row in records if cut is None or ts(row[1])<=cut])
    ds,hs=admitted(daily),admitted(four)
    idx=1 if availability=="confirmed" else 0
    di,hi=[r[idx] for r in ds],[r[idx] for r in hs]
    rows=[]
    for t in times:
        a=ds[bisect_right(di,t)-1]
        b=hs[bisect_right(hi,t)-1]
        assert a[2] is not None and b[2] is not None
        if availability=="confirmed":
            assert max(a[1],b[1])<=t
        rows.append((t,a[2],b[2],a[1],b[1]))
    return rows


def event_times(rows):
    direction=0
    events=[]
    for t,d,h,dc,hc in rows:
        desired=1 if d and h else -1 if not d and not h else 0
        if desired and desired!=direction:
            direction=desired
            events.append({"at_utc":iso(t),"direction":direction,"d1_closed_utc":iso(dc),
                           "h4_closed_utc":iso(hc),"ms":t})
    return events


def market(asset):
    available=ROOT if asset=="ETHUSDT" else PRIOR
    doc={}
    arrays={}
    for kind,iv in (("klines","1m"),("markPriceKlines","1m"),("fundingRate","fundingRate")):
        n=f"{asset}-{iv}-2024-01.zip"
        prefix=("" if kind=="fundingRate" else (kind+"-" if asset=="BTCUSDT" else ("mark-" if kind!="klines" else "")))
        path=available/(prefix+n)
        digest=sha(path)
        assert digest==path.with_suffix(".zip.CHECKSUM").read_text().split()[0]
        with ZipFile(path) as z:
            rows=[r for r in csv.reader(io.TextIOWrapper(z.open(z.namelist()[0]))) if r[0].isdigit()]
        arrays[kind]={int(r[0]):D(r[2]) if kind=="fundingRate" else tuple(map(D,r[1:6])) for r in rows}
        doc[n if kind!="markPriceKlines" else kind+"/"+n]={"sha256":digest,
            "url":f"{ARCHIVE}/{kind}/{asset}/"+("1m/" if kind!="fundingRate" else "")+n}
        if iv=="1m":
            assert len(rows)==44640 and all(t in arrays[kind] for t in range(START,END,MIN))
    return arrays,doc


def ledger(events,market):
    trade,mark,funding=(market[s] for s in ("klines","markPriceKlines","fundingRate"))
    rows=[]
    eq=peak=SEED
    max_dd=D(0)
    for entry,exit in zip(events,events[1:]):
        t,c=entry["ms"],exit["ms"]
        side=entry["direction"]
        assert exit["direction"]==-side and START<t<c<END
        raw0,raw1=trade[t][0],trade[c][0]
        # Preserve the tested screenshot's 0.001 absolute adverse offset and 1bp entry fee model.
        px,ex=raw0+side*SLIP,raw1-side*SLIP
        gross=(ex-px)*side
        fee=(px+ex)*FEE
        credits=[{"t":iso(k),"signed_usdt":-side*rate*mark[k//MIN*MIN-MIN][3]}
                 for k,rate in funding.items() if t<k<=c]
        signed=sum((r["signed_usdt"] for r in credits),D(0))
        net=gross-fee+signed
        eq+=net
        peak=max(peak,eq)
        max_dd=max(max_dd,(peak-eq)*100/peak)
        rows.append({"entry":entry["at_utc"],"exit":exit["at_utc"],"signed_qty":side,
                     "entry_price":px,"exit_price":ex,"gross":gross,"fees":fee,
                     "after_fees":gross-fee,"funding":signed,"net":net,"funding_events":credits})
    end=None
    if events:
        e=events[-1]
        t,side=e["ms"],e["direction"]
        px=trade[t][0]+side*SLIP
        mark_end=mark[END-MIN][3]
        gross=(mark_end-px)*side
        credits=[{"t":iso(k),"signed_usdt":-side*rate*mark[k//MIN*MIN-MIN][3]}
                 for k,rate in funding.items() if t<k<END]
        signed=sum((r["signed_usdt"] for r in credits),D(0))
        end={"entry":e["at_utc"],"entry_price":px,"last_official_mark_close":mark_end,
             "signed_qty":side,"unrealized_gross":gross,"entry_fee":px*FEE,
             "open_funding":signed,"open_net":gross-px*FEE+signed,"funding_events":credits}
    return {"closed":len(rows),"closed_net_wins":sum(r["net"]>0 for r in rows),
            "closed_net_win_rate_pct":sum(r["net"]>0 for r in rows)*100/len(rows) if rows else None,
            "closed_gross":sum((r["gross"] for r in rows),D(0)),
            "closed_after_fees":sum((r["after_fees"] for r in rows),D(0)),
            "closed_net":sum((r["net"] for r in rows),D(0)),
            "closed_equity_drawdown_pct":max_dd if rows else None,"ledger":rows,"residual":end}


def native(mkt):
    one=mkt["klines"]
    mark=mkt["markPriceKlines"]
    px=D("45045.799")
    unexplained=px-D("2841.599")
    bounds=lambda row: row[2]<=unexplained<=row[1]
    pre_end=[k for k in range(END-3*60*MIN,END,MIN) if bounds(mark[k])]
    exact=[k for k in range(END-3*60*MIN,END,MIN) if unexplained in one[k][:4]]
    range_matches=[k for k in range(END-3*60*MIN,END,MIN) if bounds(one[k])]
    unpack=lambda k,m:{"at_utc":iso(k),"ohlc":list(m[k][:4]),"seconds_before_end":(END-k)//1000}
    assert one[START][3]-px==SLIP and not bounds(mark[END-MIN])
    assert len([row for row in one.values() if row[:4]==one[END-MIN][:4]])==1
    return {"published_open_short":1,"published_closed":0,"publisher_implied_entry":px,
            "first_bar_close":one[START][3],"second_bar_open":one[START+MIN][0],
            "last_mark":unpack(END-MIN,mark),"last_trade":unpack(END-MIN,one),
            "implied_open_valuation_mark":unexplained,
            "recent_exact_trade_ohlc_matches":[unpack(k,one) for k in exact],
            "recent_containing_trade_minute_count":len(range_matches),
            "last_containing_trade_minute":unpack(range_matches[-1],one) if range_matches else None,
            "recent_containing_mark_minute_count":len(pre_end),
            "last_containing_mark_minute":unpack(pre_end[-1],mark) if pre_end else None,
            "scope":"Earlier range matches cannot identify the timestamp, field, or source used in the screenshot."}


def main():
    assert sha(PRIOR/"source3845.md")=="d2cb6ab96f7af90578cb38787eba29d3410872d191963e7bc992ca4136efb090"
    assert sha(PRIOR/"publisher3845.png")=="5e83997bca364e98493f248397835b061b556d3adf715b2e7d0299c855ea1e80"
    source=(PRIOR/"source3845.md").read_text(encoding="utf8")
    for token in ("//@version=4","qty=trade_size","trade_size = input(title='Trade Size in USD:', type=float, defval=1)",
                  "security('NGAS', 'D'","security('NGAS', '240'",
                  "buy_open = buy_trade and daily_trigger and h4_trigger",
                  "sel_open = sel_trade and not daily_trigger and not h4_trigger",
                  "start: 2024-01-09 00:00:00","end: 2024-01-16 00:00:00"):
        assert token in source
    input_hashes={n:sha(NG/n) for n in ("ng-60m.csv","ng-daily.csv","eia-ng.html","verify4021.py")}
    assert input_hashes["ng-60m.csv"]=="53956b41914c5cd03f83a2f9eb1340619eca2c593fada3ebe87674494ee9b15a"
    assert input_hashes["ng-daily.csv"]=="30ecf12cf4965587056e78ad756123f3f6005e0db0793c23d44f0c0144d6287e"
    all_market={asset:market(asset) for asset in ("BTCUSDT","ETHUSDT")}
    comparator={}
    decisions=range(START+MIN,END,MIN)
    assert len(decisions)==10079
    for dlabel,daily in day_inputs().items():
        for phase in range(4):
            for holiday in (True,False):
                h4=intraday(phase,holiday)
                key=f"{dlabel}_h4_phase_{phase}_holiday_clip_{holiday}"
                rows=states(daily,h4,"confirmed",decisions)
                cuts=(START+MIN,START+5*MIN,START+18*60*MIN,START+3*86_400_000,END-MIN)
                for cut in cuts:
                    prefix=list(t for t in decisions if t<=cut)
                    assert states(daily,h4,"confirmed",prefix,cut)==rows[:len(prefix)]
                events=event_times(rows)
                diagnostic=states(daily,h4,"open-visible",decisions)
                noncausal=sum(max(r[3:])>r[0] for r in diagnostic)
                assert noncausal
                comparator[key]={"start_gates":list(rows[0][1:3]),"event_count":len(events),
                    "events":events,"prefixes_verified":len(cuts),
                    "other_clock_future_sourced_minutes":noncausal,
                    "gate_minutes":{f"{d}/{h}":n for (d,h),n in sorted(Counter((r[1],r[2]) for r in rows).items())},
                    "metrics":{asset:ledger(events,m) for asset,(m,_) in all_market.items()}}
    first_gates=Counter(tuple(v["start_gates"]) for v in comparator.values())
    auth_control=json.loads((ROOT/"download-receipts.json").read_text(encoding="utf8"))
    control={n:auth_control[n]|{"sha256":sha(ROOT/n)} for n in ("control-BTC_USDT.swap.dat","control-NGAS.dat")}
    assert sorted(v["http"] for v in control.values())==[200,500]
    native_evidence=native(all_market["BTCUSDT"][0])
    result={"round":95,"strategy_id":"3845","status":"pending","results":[],
       "publisher":{"title":"Multifactor-Driven Trend Trading Strategy","name":"ChaoZhang",
          "url":"https://www.fmz.com/strategy/439065","source_sha256":sha(PRIOR/"source3845.md"),
          "original_print_sha256":sha(PRIOR/"publisher3845.png"),
          "published_chart_market":"Binance USD-M BTCUSDT","chart_interval":"1m",
          "start_utc":iso(START),"end_exclusive_utc":iso(END),"source_version":4,
          "external_symbol":"NGAS","external_timeframes":["D","240"],
          "published_receipt_public_shape":"One open short / zero closes. No trade-by-trade download linked on publisher page."},
       "fxcm_candidate_not_FMZ_binding":{
         "january_ngas_expiry":"2023-12-22","november_notice":"https://www.fxcm.com/il/client-notifications/21-11-23/",
         "february_ngas_expiry":"2024-01-25","december_notice":"https://www.fxcm.com/il/client-notifications/26-12-23/",
         "jan15_close_utc":"2024-01-15T19:30:00+00:00","jan15_reopen_utc":"2024-01-15T23:00:00+00:00",
         "defining_holiday_pdf":"https://docs.fxcorporate.com/il/clients-notification/2024/FXCMCFDHolidayHours-January2024-il-he.pdf",
         "jan15_holiday_close_after_run_end_by_hours":"3.5",
         "finding":"February 2024 is the dated FXCM candidate throughout the publisher window. This does not bind the bare FMZ symbol to FXCM."},
       "native_btc_chart":native_evidence,"current_FMZ_public_history_control":control,
       "proxied_alternative_only":{
         "router_urls":["https://trading-commodity.com/download/ng/","https://www.eia.gov/dnav/ng/hist/rngc1d.htm"],
         "reuse_local_input_hashes":input_hashes,"clock":"One minute UTC chart, use D and H4 when nominally completed and next chart open; D settlement 14:30 NY is a value-time sensitivity, not proven public dissemination.",
         "jan15_holiday_model":"The tested horizon ends before FXCM shortened close. Clipped H4 accepts only one-hour rows ending by 14:30 NY; no extrapolation.",
         "execution":"One base unit, $50,000 seed, adverse absolute $0.001 fills and 1bp per side model, signed exchange funding using the preceding minute official mark close. Only executed reversals settle, terminal position remains marked and outside closed P&L.",
         "verified_zip_receipts":{asset:m[1] for asset,m in all_market.items()},
         "first_confirmed_gate_counts":{f"{d}/{h}":n for (d,h),n in sorted(first_gates.items())},
         "variants":comparator},
       "remaining_dependency":"Native frozen FMZ NGAS provider/prefix, holiday/session and original timestamped D/240 series or saved completed native ledger. The FXCM calendar and NYMEX/EIA proxy cannot identify these. Win rate, before/after-fee P&L and drawdown remain unmeasured for the authored closed scope."}
    (ROOT/OUT).write_text(json.dumps(result,indent=2,default=str)+"\n",encoding="utf-8",newline="\n")
    print("report sha",sha(ROOT/OUT))
    print("gates",result["proxied_alternative_only"]["first_confirmed_gate_counts"],"closes",Counter(r["metrics"]["BTCUSDT"]["closed"] for r in comparator.values()))
    print("mark",native_evidence)
    for k,v in comparator.items():
        if k.endswith("phase_2_holiday_clip_True"):
            print(k,v["events"],{a:{f:x for f,x in m.items() if f not in ("residual","ledger")} for a,m in v["metrics"].items()})


if __name__=="__main__":
    main()
