"""Reproduce the frozen Binance-only proxy with official publisher checksums."""
import argparse
from bisect import bisect_left
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
import csv
from datetime import date, datetime, timezone
from decimal import Decimal as D
from hashlib import sha256
from io import BytesIO, TextIOWrapper
import json
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import urlopen
from zipfile import ZipFile

from basket_replay import CASH, PRODUCTS, SYMBOLS, close_basket, reserve

DATA="https://data.binance.vision/"
REG="4286f9692b3d57625ab3164fbc2b00ff939edcc2b54b9809e2460d7d8386b46d"
UNIT=dict(BTCUSD=D(".003"),ETHUSD=D(".03"),SOLUSD=D(3),XRPUSD=D(3))
DAY=86400
DATE=lambda t:datetime.fromtimestamp(t,timezone.utc).date().isoformat()


def check(ok,message):
    if not ok:raise ValueError(message)


def request(url):
    with urlopen(url,timeout=20) as r:return r.read()


def fetch(item,cache):
    kind,sym,m,day=item
    if kind=="force":
        pair=sym+"_PERP"
        key=f"data/futures/cm/daily/liquidationSnapshot/{pair}/{pair}-liquidationSnapshot-2024-{m:02}-{day:02}.zip"
    else:
        pair=sym+"T"
        key=f"data/futures/um/monthly/klines/{pair}/5m/{pair}-5m-2024-{m:02}.zip"
    path=cache/Path(key).name
    url=DATA+key
    try:expected=request(url+".CHECKSUM").decode().split()[0]
    except HTTPError as e:
        if kind=="force" and e.code==404:
            # Missing checksum does not itself establish that the ZIP is missing.
            try:
                request(url)
            except HTTPError as other:
                if other.code==404:return item,None,dict(url=url,status="no_daily_zip")
                raise
        raise
    b=path.read_bytes() if path.exists() else request(url)
    check(sha256(b).hexdigest()==expected,"Official checksum mismatch")
    if not path.exists():path.write_bytes(b)
    return item,path,dict(url=url,status="verified",sha256=expected)


def rows(path):
    with ZipFile(path) as archive:
        f,=archive.namelist()
        with archive.open(f) as fh, TextIOWrapper(fh,encoding="utf-8-sig",newline="") as r:
            yield from csv.DictReader(r)


def index_events(path,day,stats):
    # Admission depends only on timestamp, order side and native contract quantities.
    groups=defaultdict(set)
    for r in rows(path):
        stats["raw_rows"]+=1;t=int(r["time"])
        if DATE(t/1000)!=day:
            stats["outside_dated_file"]+=1;continue
        groups[t].add(tuple(sorted(r.items())))
    unique=sum(len(v) for v in groups.values())
    events=[]
    for t,values in groups.items():
        if len(values)!=1:
            stats["colliding_ms"]+=1;continue
        r=dict(next(iter(values)))
        if r["order_status"]!="FILLED":stats["not_fully_filled"]+=1;continue
        q,last,orig=(D(r[k]) for k in ("accumulated_fill_quantity","last_fill_quantity","original_quantity"))
        if not (all(x.is_finite() for x in (q,last,orig)) and r["side"] in ("BUY","SELL")
                and 0<last<=q==orig and q==q.to_integral_value()):
            stats["invalid_quantities_or_side"]+=1;continue
        events.append((t,r["side"],int(q)))
    stats["distinct_dated_rows"]+=unique
    stats["accepted_rows"]+=len(events)
    return events


def klines(path,start,end):
    out={}
    for r in rows(path):
        ms=int(r["open_time"]);t=ms//1000
        if not start<=t<end:continue
        check(ms%300000==0 and int(r["close_time"])==ms+299999 and t not in out,"Bad USD-M kline clock")
        bar={k:float(r[k]) for k in ("open","high","low","close","volume")}
        check(0<bar["low"]<=min(bar["close"],bar["open"])<=max(bar["close"],bar["open"])<=bar["high"]
              and bar["volume"]>=0,"Bad USD-M kline values")
        out[t]=dict(time=t,**bar)
    return out


def side(events,times,t):
    a=(t-1860)*1000;b=(t-360)*1000;c=(t-60)*1000
    ia,ib,ic=(bisect_left(times,k) for k in (a,b,c))
    peak={"BUY":0,"SELL":0}
    for _,s,q in events[ia:ib]:peak[s]=max(peak[s],q)
    last={s for _,s,_ in events[ib:ic]}
    if peak["SELL"]>=2*max(1,peak["BUY"]) and "SELL" not in last:return 1
    if peak["BUY"]>=2*max(1,peak["SELL"]) and "BUY" not in last:return -1
    return 0


def evaluate(m,paths,products):
    start=int(datetime(2024,m,1,tzinfo=timezone.utc).timestamp());end=start+15*DAY
    event={};times={};files={};tapes={};stats=Counter()
    for s in SYMBOLS:
        ev=[];days=set()
        for d in range(1,16):
            path=paths["force",s,m,d]
            if path:
                day=date(2024,m,d).isoformat();days.add(day);ev.extend(index_events(path,day,stats))
        event[s]=sorted(ev);times[s]=[r[0] for r in event[s]];files[s]=days
        tapes[s]=klines(paths["price",s,m,0],start,end)
    orders=[dict(symbol=s,quantity=str(UNIT[s]),leverage=5) for s in SYMBOLS]
    tally=Counter();per_symbol=Counter();raw=[];settled=[]
    cash=CASH;peak=CASH;drawdown=D(0);busy=start;daily=defaultdict(D)
    for t in range(start+2100,end-600,300):
        tally["scheduled"]+=1
        if t%3600==0 or t//3600!=(t+600)//3600:tally["funding_boundary"]+=1;continue
        needed={DATE(t-1860),DATE(t-60-.001)}
        if any(not needed<=days for days in files.values()):tally["missing_force_file"]+=1;continue
        tally["feature_covered"]+=1
        sides={s:side(event[s],times[s],t) for s in SYMBOLS}
        per_symbol.update([s for s,d in sides.items() if d])
        if not all(sides.values()):continue
        tally["raw_four"]+=1
        observation=dict(time=t,side=sides);raw.append(observation)
        if t<busy:
            observation["status"]="busy_or_suspended";continue
        prior={s:tapes[s].get(t-300) for s in SYMBOLS}
        if any(b is None or b["volume"]<=0 for b in prior.values()):
            observation["status"]="prior_price_missing";continue
        prices={s:D(str(b["close"])) for s,b in prior.items()};loss=max(D(0),-daily[(t+19800)//DAY])
        observation["five_x_margin_before_buffers"]=float(sum(prices[s]*UNIT[s] for s in SYMBOLS)/5)
        if reserve(orders,prices,sides,products,cash,loss) is None:
            observation["status"]="planning_veto";continue
        if any(t not in tapes[s] or tapes[s][t]["volume"]<=0 for s in SYMBOLS):
            observation["status"]="entry_unobservable";continue
        if any(t+300 not in tapes[s] for s in SYMBOLS):
            observation["status"]="exit_unobservable";busy=end;continue
        state,row=close_basket(tapes,t,orders,sides,products,cash,loss)
        observation["status"]=state
        if state=="exit_unobservable":busy=end
        if state!="settled":continue
        for l in row["legs"]:
            net=D(str(l["gross"]))-D(str(l["fee"]))-D(str(l["drag"]))
            daily[(l["exit"]+19800)//DAY]+=net
        net=sum(D(str(row[k]))*(1 if k=="gross" else -1) for k in ("gross","fee","drag"))
        cash+=net;busy=row["exit"];peak=max(peak,cash);drawdown=max(drawdown,peak-cash);settled.append(row)
    n=len(settled)
    metrics=None
    if n:
        gross,fee,drag=[sum(D(str(r[k])) for r in settled) for k in ("gross","fee","drag")]
        wins=sum(r["gross"]>r["fee"]+r["drag"] for r in settled)
        metrics=dict(settled=n,wins=wins,win_rate=wins/n,gross_usdt=float(gross),modeled_fees=float(fee),
                     modeled_drag=float(drag),net_usdt=float(cash-CASH),stress_net_usdt=float(gross-D("1.5")*(fee+drag)),
                     max_closed_equity_drawdown_usdt=float(drawdown))
    return dict(month=m,dates_per_symbol={s:len(files[s]) for s in SYMBOLS},
        common_event_file_dates=sorted(set.intersection(*files.values())),rows=stats,
        usd_m_active_bars={s:sum(b["volume"]>0 for b in tapes[s].values()) for s in SYMBOLS},
        total_5m_prices={s:len(tapes[s]) for s in SYMBOLS},decisions=tally,directional_clocks=per_symbol,
        raw_proposals=raw,outcomes=dict(Counter(r["status"] for r in raw)),settled=n,metrics=metrics,baskets=settled)


def run(cache,out):
    protocol=Path(__file__).with_name("round10proxy-protocol.md").read_bytes().replace(b"\r\n",b"\n")
    check(sha256(protocol).hexdigest()==REG,"Registration mismatch")
    cache.mkdir(parents=True,exist_ok=True)
    tasks=[(k,s,m,d) for m in (4,5,6) for s in SYMBOLS for k in ("force","price")
           for d in (range(1,16) if k=="force" else [0])]
    paths={};manifest=[]
    with ThreadPoolExecutor(max_workers=6) as pool:
        for item,path,proof in pool.map(lambda q:fetch(q,cache),tasks):
            paths[item]=path;manifest.append(proof)
    products=json.loads(PRODUCTS.read_bytes())["products"]
    study=dict(registration_sha256=REG,products_sha256=sha256(PRODUCTS.read_bytes()).hexdigest(),
               data_source="Binance COIN-M forced snapshot and USD-M execution-price proxy only",
               source_files=manifest,periods=[evaluate(m,paths,products) for m in (4,5,6)])
    out.write_text(json.dumps(study,indent=2,sort_keys=True,allow_nan=False)+"\n",encoding="utf8")


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--cache",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True);a=p.parse_args();run(a.cache,a.out)
