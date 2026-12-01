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
START=datetime(2023,8,13,tzinfo=UTC)
END=datetime(2023,9,12,tzinfo=UTC)
SOURCE="https://raw.githubusercontent.com/fmzquant/strategies/7853bb2bf262c4567ac238d3552d97f0e50cb801/%E5%A4%9A%E6%97%B6%E6%AE%B5MACD-StochRSI%E7%BB%84%E5%90%88%E7%AD%96%E7%95%A5Multi-Timeframe-MACD-StochRSI-Combo-Strategy.md"
SOURCE_SHA="6a2514b6109866ad2b5bd44438222741c88f7e7e25355a0acdb9152001e46834"
NAME="fmz-native-round94-4021-ngas-clock.json"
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
    k=rolling_average(z,3)
    d=rolling_average(k,3)
    return [(ts(o),ts(c),a[i]>=b[i] and k[i]>=d[i] if b[i] is not None and d[i] is not None else None)
            for i,(o,c,_) in enumerate(bars)]


def raw_daily():
    dataset=list(csv.DictReader((ROOT/"ng-daily.csv").open(encoding="utf-8")))
    daily={}
    for row in dataset:
        day=date.fromisoformat(row["date"])
        if date(2020,1,1)<=day<=date(2023,9,13):
            v=D(row["close"])
            assert D(row["low"])<=v<=D(row["high"])
            daily[day]=v
    return daily


def eia_daily():
    data={}
    soup=BeautifulSoup((ROOT/"eia-ng.html").read_bytes(),"html.parser")
    for tr in soup.select("tr"):
        cols=[x.get_text(" ",strip=True) for x in tr.select("td")]
        if len(cols)!=6:continue
        m=re.match(r"^(\d{4}) ([a-zA-Z]{3})-\s*(\d+)\s+to\s+",cols[0])
        if not m:continue
        first=datetime.strptime(" ".join(m.groups()),"%Y %b %d").date()
        if date(2019,12,30)<=first<=date(2023,9,13):
            for i,value in enumerate(cols[1:]):
                day=first+i*DAY
                if value and value not in ("NA","-","--") and date(2020,1,1)<=day<=date(2023,9,13):
                    assert day not in data
                    data[day]=D(value)
    return data


def d1_bars(daily,end):
    return [(datetime.combine(d-DAY,time(18),NY).astimezone(UTC),
             datetime.combine(d,end,NY).astimezone(UTC),v) for d,v in sorted(daily.items())]


def h4_bars(phase):
    src=list(csv.DictReader((ROOT/"ng-60m.csv").open(encoding="utf8")))
    assert sha("ng-60m.csv")=="53956b41914c5cd03f83a2f9eb1340619eca2c593fada3ebe87674494ee9b15a"
    tapes=defaultdict(list)
    for row in src:
        opened=datetime.strptime(row["datetime_et"],"%Y-%m-%d %H:%M").replace(tzinfo=NY)
        if not date(2023,1,2)<=opened.date()<=date(2023,9,13):continue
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
            "open_terminal":tail,"scope":"Author source rule on explicit NYMEX NG sensitivity. One base unit and a fixed no-stacking execution model."}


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



def source():
    assert sha("source4021.md")==SOURCE_SHA
    text=(ROOT/"source4021.md").read_text("utf8")
    pine=re.search(r"\x60{3} pinescript\s+([\s\S]+?)\n\x60{3}",text)[1]
    lines=[r.strip() for r in pine.splitlines() if not r.lstrip().startswith("//")]
    assert "//@version=2" in pine
    assert "start: 2023-08-13 00:00:00" in lines and "end: 2023-09-12 00:00:00" in lines
    assert "period: 1h" in lines and "basePeriod: 15m" in lines
    assert re.findall(r"security\('NGAS', '(D|240)'",pine)==["D","240"]
    assert "lookahead" not in pine and not any(r.startswith("strategy(") for r in lines)
    assert "trade_size = input(title='Trade Size in BTC:',  defval=1)" in lines
    assert "buy_trade = input(title='Perform buy trading?',  defval=true)" in lines
    assert "sel_trade = input(title='Perform sell trading?',  defval=true)" in lines
    assert "srsi_smooth = input(title='SRSI Smoothing:', defval=3)" in lines
    assert "srsi_signal_smooth = input(title='SRSI Signal Smoothing:', defval=3)" in lines
    assert "sel_open = sel_trade and daily_trigger and h4_trigger" in lines
    assert "buy_open = buy_trade and not daily_trigger and not h4_trigger" in lines
    assert "sel_close = not buy_trade and not daily_trigger and not h4_trigger" in lines
    assert "buy_close = not sel_trade and daily_trigger and h4_trigger" in lines
    out=[]
    for buy in (True,False):
        for sell in (True,False):
            for day,four in ((True,True),(True,False),(False,True),(False,False)):
                bullish=day and four
                bearish=not day and not four
                events=[label for label,flag in (("open short",sell and bullish),("close short",not buy and bearish),
                                                 ("open long",buy and bearish),("close long",not sell and bullish)) if flag]
                out.append({"buy_enabled":buy,"sell_enabled":sell,"daily":day,"h4":four,"source_order_calls":events})
    assert all(not any(c.startswith("close") for c in a["source_order_calls"]) for a in out[:4])
    return {"saved_start":"2023-08-13 00:00","saved_end":"2023-09-12 00:00","chart":"1h","base":"15m",
            "version":2,"signal_ticker":"NGAS","signal_security_resolution":["D","240"],"original_exchange":"Futures_Binance",
            "original_symbol":"BTC_USDT","authored_size":1,"smoothing":[3,3],"order_conditions":out,
            "source_family":"4021 uses DGAZ title in a comment, reverse directional gates, explicit one-unit qty and default disabled direct close paths. The 2015 related UGAZ original and archived FMZ #3845 preserve ordinary trend directional gates. #3845 uses Pine v4, a one-minute January 2024 window and its own native public record. Its host receipt does not attest to #4021."}


def current_control():
    parameters={"detail":"true","round":"true","event":"feed","eid":"Futures_Binance","period":14400000,
                "from":1691856000,"to":1694476800,"feeder":"local","depth":5,"trades":0,"custom":0}
    control=json.loads((ROOT/"control-BTC_USDT.swap.dat").read_bytes())
    msg=(ROOT/"control-NGAS.dat").read_bytes().strip()
    assert control["detail"]["symbol"]=="BTC_USDT.swap"
    assert len(control["data"])>=180
    assert msg==b"Futures_Binance.NGAS not invalid"
    return {"urls":{s:"https://q.fmz.com/data/history?"+urlencode({**parameters,"symbol":s}) for s in ("BTC_USDT.swap","NGAS")},
            "direct_BTC_control_http_status":200,"direct_BTC_n_4h_rows":len(control["data"]),
            "direct_NGAS_on_saved_exchange_http_status":500,"direct_NGAS_same_exchange_message":msg.decode(),
            "digest":{s:sha(f"control-{s}.dat") for s in ("BTC_USDT.swap","NGAS")},
            "caveat":"Current public historical API check with dates; private 2023 FMZ Pine symbol lookup could differ."}


def check_ledgers(rows):
    group={}
    for r in rows:
        key=r["timing"]
        agg=group.setdefault(key,{market:{"trades":[],"net":[],"net_wins":[],"drawdown":[],"marked_unsettled":[]} for market in ("BTCUSDT","ETHUSDT")})
        sequence=r["exposure_path"]
        assert len({x[0] for x in sequence})==len(sequence)
        assert all(a[1]!=b[1] for a,b in zip(sequence,sequence[1:]))
        for symbol,v in r["proxy_crypto_ledgers"].items():
            ledger=v["ledger"]
            assert v["closed"]==len(ledger)==len(sequence)-1
            assert v["unsettled"]==1
            assert sum(x["gross"]-x["fee"]+x["funding"] for x in ledger)==v["metrics"]["net"]["pnl"]
            assert sum((x["fee"] for x in ledger),D(0))==v["fees"]
            agg[symbol]["trades"].append(v["closed"])
            agg[symbol]["net"].append(v["metrics"]["net"]["pnl"])
            agg[symbol]["net_wins"].append(v["metrics"]["net"]["wins"])
            agg[symbol]["drawdown"].append(v["metrics"]["net"]["drawdown_usdt"])
            agg[symbol]["marked_unsettled"].append(v["open_terminal"]["marked_net_open"])
    return {timing:{m:{y:[min(z),max(z)] for y,z in v.items()} for m,v in agg.items()} for timing,agg in group.items()}


def main():
    rules=source()
    control=current_control()
    daily=raw_daily()
    eia=eia_daily()
    test_dates=[x for x in sorted(daily) if date(2023,8,13)<=x<=date(2023,9,12) and x in eia]
    differences=[(x.isoformat(),daily[x],eia[x]) for x in test_dates if daily[x]!=eia[x]]
    data={s:market(s) for s in ("BTCUSDT","ETHUSDT")}
    cases=study(data,daily,eia)
    assert len(cases)==16
    stats=check_ledgers(cases)
    report={
        "id":4021,"source_sha256":SOURCE_SHA,"source_rules":rules,
        "sources":{"pinned_source":SOURCE,"FMZ":"https://www.fmz.com/strategy/426558",
                   "FMZ_declaration_and_interface":"https://www.fmz.com/digest-topic/9637",
                   "FMZ_security_merges":"https://www.fmz.com/doc/9293",
                   "pine_v2_historical_witness":"https://www.tradingview.com/pine-script-docs/concepts/other-timeframes-and-data/",
                   "v3_reversal_reference":"https://www.tradingview.com/pine-script-docs/v3/essential/strategies/",
                   "NGAS_current_TradingView_symbol":"https://www.tradingview.com/symbols/NGAS/",
                   "FXCM_NGAS_product":"https://www.fxcm.com/uk/help/commodities-ngas/",
                   "DGAZ_ETN_delisting_and_acceleration":"https://www.sec.gov/Archives/edgar/data/1053092/000095010320015721/dp134372_ex9901.htm",
                   "related_UGAZ_public_origin":"https://www.tradingview.com/script/xSCahcKw-RS-Khizon-UGAZ-Strategy-V0/",
                   "independent_hourly_historical_NG":"https://trading-commodity.com/download/ng/",
                   "official_EIA_NG_near_month_daily":"https://www.eia.gov/dnav/ng/hist/rngc1d.htm"},
        "native_evidence":{"entry_ledger_available":False,"closed_performance_verifiable":False,
                           "FMZ_market_data_control":control,
                           "commented_header":"Permitted by FMZ docs, including a tutorial predating this publication. It does not establish original interface settings.",
                           "DGAZ_identity":"An inverse natural-gas ETN already delisted when the issuer announced its 2020 acceleration. The text occurs in a commented title only. Source signals read NGAS and placements target the Binance crypto chart.",
                           "original_active_provider":"The present TradingView NGAS page is branded FXCM. Historical FXCM contract roll and broker session are distinct from the independently downloaded NYMEX nearby series. There is no attributable published host feed or native fills for this item. The 2024 #3845 native receipt is a different scope."},
        "verified_archives":{"natural_gas_hourly_sha256":sha("ng-60m.csv"),"natural_gas_daily_sha256":sha("ng-daily.csv"),
                             "official_EIA_capture_sha256":sha("eia-ng.html"),"official_daily_matching_calendar":len(test_dates),
                             "daily_reference_discrepancies":differences,"crypto":{k:v["archive"] for k,v in data.items()}},
        "diagnostic_proxy_only":{"signal_series":"Trading-Commodity public NYMEX NG continuous nearby hourly and raw daily files. Several provider settle observations have an independent official EIA cross-check. No exact NGAS broker identity is assigned.",
                                "merge_and_execution":"Four 4h session phases and UTC/UTC+8 saved chart clocks. The causal run uses completed native 4h and daily proxy bars, with a 17:00 NY close interpretation for the daily input. The historical v2 open-time merge intentionally leaks final higher-timeframe figures and is excluded from causal inference. Cycles are opposite-alignment market reversals with zero stacking and an explicit next hourly open.",
                                "cost":"One BTC on BTCUSDT and a separately disclosed same-unit ETH transfer. Two basis points adverse per leg embedded in gross, 5 bps taker fee per side, raw dated Binance funding over the existing position with marks, 50,000 USDT drawdown denominator. Scoped check of quote/cost consequences only.",
                                "metrics_ranges":stats,"rows":cases},
        "coverage":[[4021,"Pending · native NGAS not identified; completed proxy reversals isolated",
                    "Verified Pine v2 inverted default entry gates and inactive direct closes on the pinned FMZ source. 16 proxy-clock BTC/ETH studies produce modeled outcomes using archived nearby NG futures. They do not recover exact FXCM-or-other NGAS inputs or original FMZ order records. Current public FMZ Binance connector rejects NGAS. No native score."]],
        "results":[],
        "artifact_sha256":{n:sha(n) for n in ("fetch4021.py","verify4021.py","reproduce4021.md")}
    }
    save(NAME,report)
    print("daily comparison matches",len(test_dates)-len(differences),"of",len(test_dates))
    print("closed net proxy ranges",stats)
    print("report",sha(NAME))


if __name__=="__main__":
    main()
