"""Reconstruct the two registered R6 UTC sessions on a fixed 14-day calendar."""
from collections import Counter,defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime,timedelta,timezone
from decimal import Decimal as D
import gzip
from hashlib import sha256
import json
from math import isfinite
from pathlib import Path
import sys
import time
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import urlopen

from basket_replay import PRODUCTS
import round6_inputs as inputs
from round6_rules import SYMBOLS,propose
from round6_live import decode,source as bin_rest,PATHS
from lag_response import trial

ROOT=Path(__file__).resolve().parent
DIR=Path("F:/Trade-research-scratch/r6_clock_history")
SPEC="6e763cbfc6ffee03feff2d6dceed9afbe717fd9ce307b84126a209b6cf0f5849"
PACK=ROOT/"r6_clock_history_inputs.json.gz"
RESULT=ROOT/"r6_clock_history_results.json"
API="https://cdn-ind.testnet.deltaex.org/v2/history/candles"
FAMILY="large_trader_divergence"
SESSION=dict(london=(7*60+55),newyork=(14*60+25))
KEYS=("time","open","high","low","close","volume")


def digest(b):return sha256(b).hexdigest()


def serial(x):return json.dumps(x,sort_keys=True,separators=(",",":"),allow_nan=False).encode()


def iso(t):return datetime.fromtimestamp(t,timezone.utc).date().isoformat()


def schedule():
    start=int(datetime(2026,11,19,tzinfo=timezone.utc).timestamp())
    dates={}
    for j in range(14):
        midnight=start+86400*j
        dates[iso(midnight)]={s:[midnight+mins*60+i*300 for i in range(18)] for s,mins in SESSION.items()}
    return dates


def hashfile(path):return digest(path.read_bytes().replace(b"\r\n",b"\n"))


def pins():
    assert hashfile(ROOT/"r6_clock_history_protocol.md")==SPEC
    source_files=["round6_rules.py","round6_inputs.py","round6_live.py","basket_replay.py","positioning_session_london.json","positioning_session_newyork.json","lag_response.py","account_edge_replay.py"]
    files={n:hashfile(ROOT/n) for n in source_files}
    for s,mins in SESSION.items():
        reg=json.loads((ROOT/("positioning_session_"+s+".json")).read_bytes())
        assert reg["slots"]==18 and reg["first"]%86400==mins*60 and reg["last"]-reg["first"]==17*300
        assert all(h==files[n] for n,h in reg["versions"].items() if n in files)
    return files


def rest_for_day(day,s):
    # A missing daily ZIP may be recovered using one identical Binance limit query per session/stream.
    result={};receipts=[]
    for label,slots in schedule()[day].items():
        lo,hi=slots[0]-2400,slots[-1]-600
        size=(hi-lo)//300+1; observed={}
        for k in PATHS:
            path=DIR/f"rest-{day}-{label}-{s}-{k}.gz"
            try:
                if path.exists():rc=json.loads(gzip.decompress(path.read_bytes()))
                else:
                    rc=bin_rest(k,s,lo,size);path.write_bytes(gzip.compress(serial(rc),mtime=0))
                rows=decode(k,s,rc,lo,size)
                assert digest(serial(rc["rows"]))==rc["rows_sha256"]
                receipts.append({kk:rc[kk] for kk in ("url","body_sha256","rows_sha256")})
            except (OSError,ValueError,KeyError) as e:
                receipts.append(dict(kind=k,status="unavailable",error=type(e).__name__,day=day,symbol=s));continue
            observed[k]=rows
        if len(observed)==4:
            for t in range(lo,hi+1,300):
                r=dict(time=t)
                for q in observed.values():r.update(q[t])
                result[t]=r
    return result,receipts


def bin_day(job):
    day,s=job;pair=s+"T"
    urls=[f"{inputs.BASE}/daily/klines/{pair}/5m/{pair}-5m-{day}.zip",
          f"{inputs.BASE}/daily/metrics/{pair}/{pair}-metrics-{day}.zip"]
    receipts=[inputs.fetch((DIR,u)) for u in urls]
    if any(q["status"]!="verified" for q in receipts):
        raw,extra=rest_for_day(day,s);return day,s,raw,dict(kind="public_rest_fallback",records=receipts+extra)
    merged={}
    for u in urls:
        path=DIR/u.rsplit("/",1)[-1];metric="-metrics-" in path.name;seen=set()
        for r in inputs.rows(path):
            if metric:
                assert r["symbol"]==pair
                t=int(datetime.fromisoformat(r["create_time"]).replace(tzinfo=timezone.utc).timestamp())
                keys=("sum_open_interest","sum_toptrader_long_short_ratio","count_long_short_ratio")
                if any(r[k].lower().strip() in ("","nan","null") for k in keys):continue
                part=dict(zip(("oi","top","crowd"),map(float,(r[k] for k in keys))))
            else:
                t=int(r["open_time"])//1000;assert int(r["close_time"])==(t+300)*1000-1
                part=dict(close=float(r["close"]),volume=float(r["volume"]),buy=float(r["taker_buy_volume"]))
            assert t%300==0 and t not in seen;seen.add(t)
            if iso(t)!=day:continue
            q=merged.setdefault(t,dict(time=t));q.update(part)
    out={t:r for t,r in merged.items() if len(r)==7 and all(isfinite(v) for v in r.values()) and
         min(r["close"],r["oi"],r["top"],r["crowd"])>0 and 0<=r["buy"]<=r["volume"]}
    return day,s,out,dict(kind="verified_archives",records=receipts)


def delta(job):
    s,res,start,end=job
    url=API+"?"+urlencode(dict(symbol=s,resolution=res,start=start,end=end))
    path=DIR/(digest(url.encode())+".gz")
    if not path.exists():
        for i in range(4):
            try:
                with urlopen(url,timeout=20) as f:raw=f.read()
                assert json.loads(raw)["success"] is True
                path.write_bytes(gzip.compress(raw,mtime=0));break
            except (OSError,ValueError):
                if i==3:raise
                time.sleep(i+1)
    raw=gzip.decompress(path.read_bytes());data=json.loads(raw);assert data["success"] is True
    result={}
    for r in data["result"]:
        t=r["time"];vol=r.get("volume") or 0
        assert start<=t<=end and not t%(60 if res=="1m" else 300) and t not in result
        assert 0<r["low"]<=min(r["open"],r["close"])<=max(r["open"],r["close"])<=r["high"] and vol>=0 and int(vol)==vol
        result[t]=[r[k] for k in KEYS[:-1]]+[vol]
    return s,start,result,dict(url=url,sha256=digest(raw),rows=len(result))


def decision(t,binance,delta_rows):
    if t%3600==0 or t//3600!=(t+600)//3600:return "funding_boundary",None
    ext={s:[binance[s].get(k) for k in range(t-2400,t-300,300)] for s in SYMBOLS}
    hist={s:[delta_rows[s].get(k) for k in range(t-7200,t,300)] for s in SYMBOLS}
    if any(None in bars for bars in ext.values()):return "missing_binance_features",None
    if any(None in bars for bars in hist.values()):return "missing_delta_history",None
    if any(bars[-1][5]<=0 for bars in hist.values()):return "inactive_prior",None
    proposals=propose(ext,{s:bars[-1][4] for s,bars in hist.items()})
    sides=proposals[FAMILY]
    return ("signal",sides) if sides is not None else ("no_signal",None)


def capture():
    DIR.mkdir(exist_ok=True,parents=True);files=pins();schedules=schedule()
    doc=dict(protocol=SPEC,files=files,dates={},binance=[],testnet=[],products=json.loads(PRODUCTS.read_bytes())["products"])
    with ThreadPoolExecutor(7) as pool:
        market=list(pool.map(bin_day,[(day,s) for day in schedules for s in SYMBOLS]))
        jobs=[(s,"5m",sessions["london"][0]-7200,sessions["newyork"][-1]-1) for sessions in schedules.values() for s in SYMBOLS]
        history=list(pool.map(delta,jobs))
    features=defaultdict(dict);test=defaultdict(dict)
    for day,s,raw,receipt in market:
        features[day][s]=raw;doc["binance"].append(dict(day=day,symbol=s,**receipt))
    for sym,start,raw,r in history:test[iso(start)][sym]=raw;doc["testnet"].append(r)
    more=[]
    for day,windows in schedules.items():
        times=sorted(t for vals in windows.values() for t in vals)
        tags=set(k for t in times for k in range(t-2400,t-300,300))
        previous=set(k for t in times for k in range(t-7200,t,300))
        doc["dates"][day]=dict(binance={s:[r for k,r in sorted(features[day][s].items()) if k in tags] for s in SYMBOLS},
            delta={s:[r for k,r in sorted(test[day][s].items()) if k in previous] for s in SYMBOLS},minute={},minute_receipts=[])
        for t in times:
            if decision(t,features[day],test[day])[0]=="signal":more.append((day,t))
    if more:
        need=defaultdict(set)
        for day,t in more:need[day].update(range(t-60,t+601,60))
        jobs=[(s,"1m",min(ts),max(ts)+59) for day,ts in need.items() for s in (*SYMBOLS,*["MARK:"+s for s in SYMBOLS])]
        with ThreadPoolExecutor(6) as pool:results=list(pool.map(delta,jobs))
        for s,start,raw,r in results:
            day=iso(start);rec=doc["dates"][day]
            rec["minute"][s]=[v for k,v in sorted(raw.items()) if k in need[day]];rec["minute_receipts"].append(r)
    data=gzip.compress(serial(doc),mtime=0)
    if PACK.exists():assert PACK.read_bytes()==data
    else:PACK.write_bytes(data)


def evaluate():
    files=pins();buf=PACK.read_bytes();doc=json.loads(gzip.decompress(buf));assert doc["files"]==files and doc["protocol"]==SPEC
    result=dict(protocol=SPEC,inputs_sha256=digest(buf),dates={},signals=[],orders=0)
    for day,sched in schedule().items():
        piece=doc["dates"][day]
        b={s:{x["time"]:x for x in rr} for s,rr in piece["binance"].items()}
        d={s:{x[0]:x for x in rr} for s,rr in piece["delta"].items()}
        prices={s:{x[0]:dict(zip(KEYS,x)) for x in rr} for s,rr in piece["minute"].items()}
        date_info={}
        for sess,clocks in sched.items():
            history=[]
            for t in clocks:
                reason,side=decision(t,b,d)
                item=dict(t=t,state=reason);history.append(item)
                if side:
                    item["side"]=side
                    status=trial(t,prices,doc["products"],side,D("136.80"),D(0))
                    result["signals"].append(dict(t=t,day=day,session=sess,sides=side,standalone=status))
            date_info[sess]=dict(clocks=history,counts=Counter(q["state"] for q in history))
        result["dates"][day]=date_info
    result["summary"]=summaries(result)
    return result


def summaries(result):
    out={}
    dates=result["dates"]
    for group in ("all","weekday","weekend"):
        subset=[day for day in dates if group=="all" or (datetime.fromisoformat(day).weekday()>=5)==(group=="weekend")]
        info={};firsts=Counter();uncertain_first=0
        for sess in SESSION:
            clock_counts=Counter();yes=unknown=0
            for day in subset:
                values=dates[day][sess]["counts"];clock_counts.update(values)
                if values.get("signal",0):yes+=1
                elif values.get("missing_binance_features",0) or values.get("missing_delta_history",0):unknown+=1
            info[sess]=dict(days=len(subset),scheduled=sum(clock_counts.values()),states=clock_counts,
                days_with_signal=yes,days_no_signal_with_missing=unknown,observed_fraction=yes/len(subset),
                possible_fraction_upper=(yes+unknown)/len(subset))
        for day in subset:
            a,b=[dates[day][s]["counts"] for s in SESSION]
            first="london" if a.get("signal") else "newyork" if b.get("signal") else "none_observed"
            firsts[first]+=1
            if first!="london" and (a.get("missing_binance_features") or a.get("missing_delta_history")):uncertain_first+=1
        out[group]=dict(sessions=info,days=len(subset),first_observed_session=firsts,days_with_unconfirmed_london_precedence=uncertain_first)
    return out


if __name__=="__main__":
    if "--capture" in sys.argv:capture()
    r=evaluate()
    if "--write" in sys.argv:RESULT.write_bytes(serial(r)+b"\n")
    assert json.loads(RESULT.read_bytes())==r
    for day,ss in r["dates"].items():print(day,[(k,v["counts"]) for k,v in ss.items()])
    print("Signals:",[(q["day"],q["session"],q["t"],q["standalone"]["status"]) for q in r["signals"]])

