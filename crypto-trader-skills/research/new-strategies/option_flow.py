"""Capture and replay the predeclared Deribit inverse-option signed premium study."""
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from decimal import Decimal
import gzip
from hashlib import sha256
import json
from math import log
from pathlib import Path
import re
import sys
import time
from urllib.parse import urlencode
from urllib.request import urlopen

import alt_public_capture
from calendar_impulse import evaluate, tape
from calendar_impulse_capture import KEYS, NAMES
from crosslead_v2 import load
from peer_public_capture import source_job

ROOT = Path(__file__).resolve().parent
CACHE = Path("F:/Trade-research-scratch/option_flow")
PROTO = "78af95287824feecbc01c913cc21eb01c3f5cfc44bafa37d700a1cef8bb9ed50"
EVIDENCE = ROOT/"option_flow_inputs.json.gz"
OUTPUT = ROOT/"option_flow_results.json.gz"
MARKET = ROOT/"option_flow_delta.json.gz"
CODES = ("BTC","ETH")
BLOCKS = {"nov11_20":"2026-11-11","nov22_dec01":"2026-11-22"}
EXCL = ("block_trade_id","block_trade_leg_count","block_rfq_id","block_delayed","combo_id","combo_trade_id","legs")


def digest(raw): return sha256(raw).hexdigest()


def freeze():
    assert digest((ROOT/"option_flow_protocol.md").read_bytes().replace(b"\r\n",b"\n"))==PROTO


def write(path,obj):
    raw=json.dumps(obj,sort_keys=True,separators=(",",":"),allow_nan=False).encode()
    z=gzip.compress(raw,mtime=0)
    if path.exists():assert gzip.decompress(path.read_bytes())==raw
    else:path.write_bytes(z)


def unpack(path):return json.loads(gzip.decompress(path.read_bytes()))


def clocks(first):
    day=int(datetime.fromisoformat(first+"T00:00:00+00:00").timestamp())
    return [day+i*86400+h*3600+m*60 for i in range(10) for h,m in ((8,20),(14,35))]


def request(coin,a,b,sort,host="history"):
    url="https://"+host+".deribit.com/api/v2/public/get_last_trades_by_currency_and_time?"+urlencode(dict(
        currency=coin,kind="option",start_timestamp=a,end_timestamp=b,sorting=sort,count=1000,include_old="true"))
    f=CACHE/(digest(url.encode())+".gz")
    if not f.exists():
        for i in range(5):
            try:
                with urlopen(url,timeout=15) as r: raw=r.read()
                j=json.loads(raw)
                if "result" not in j:raise ValueError(str(j)[:180])
                f.write_bytes(gzip.compress(raw,mtime=0));break
            except (OSError,ValueError):
                if i==4:raise
                time.sleep(2**i)
    raw=gzip.decompress(f.read_bytes());j=json.loads(raw)
    assert j["testnet"] is False and j["jsonrpc"]=="2.0"
    out=j["result"];p=out["trades"]
    assert all(a<=v["timestamp"]<=b for v in p)
    assert all((x["timestamp"]<=y["timestamp"] if sort=="asc" else x["timestamp"]>=y["timestamp"]) for x,y in zip(p,p[1:]))
    return p,dict(url=url,sha256=digest(raw),start=a,end=b,more=out["has_more"],count=len(p),currency=coin)


def pages(coin,a,b,sort="asc",host="history"):
    rows,header=request(coin,a,b,sort,host)
    if not header["more"]:return rows,[header]
    if a==b:raise ValueError("One-millisecond page saturated")
    mid=(a+b)//2
    first,ra=pages(coin,a,mid,sort,host)
    second,rb=pages(coin,mid+1,b,sort,host)
    return first+second,[header,*ra,*rb]


def take(row):
    keys=("instrument_name","timestamp","trade_id","direction","price","amount","index_price",*EXCL)
    return {k:row[k] for k in keys if k in row}


def capture_options():
    freeze();CACHE.mkdir(parents=True,exist_ok=True)
    pairs=[(s,1000*(t-1500),1000*(t-300)-1) for block in BLOCKS.values() for t in clocks(block) for s in CODES]
    def job(q):
        s,a,b=q;rows,headers=pages(s,a,b)
        return dict(currency=s,start=a,end=b,rows=[take(x) for x in rows],headers=headers)
    with ThreadPoolExecutor(4) as pool:rows=list(pool.map(job,pairs))
    controls=[]
    for s in CODES:
        for day in ("2026-11-11","2026-12-02"):
            t=clocks(day)[0]; a,b=1000*(t-1500),1000*(t-900)-1
            asc,pa=pages(s,a,b);desc,pd=pages(s,a,b,"desc")
            assert sorted([take(x) for x in asc],key=lambda r:r["trade_id"])==sorted([take(x) for x in desc],key=lambda r:r["trade_id"])
            current,pc=pages(s,a,b,"asc","www")
            controls.append(dict(currency=s,day=day,asc=pa,desc=pd,current=pc,archived=len(asc),www=len(current)))
    write(EVIDENCE,dict(protocol=PROTO,windows=rows,controls=controls))


def feature(curr,begin,end,raw):
    counts=Counter();by_id={};names=set();net=Decimal(0);turnover=Decimal(0)
    for r in raw:
        if not begin<=r["timestamp"]<end:continue
        key=r["trade_id"]
        if key in by_id:
            if by_id[key]!=r:return dict(status="conflict",side=None)
            counts["identical_duplicate"]+=1;continue
        by_id[key]=r
        if any(r.get(k) for k in EXCL):counts["block_or_combo"]+=1;continue
        match=re.fullmatch(curr+r"-(\d{1,2}[A-Z]{3}\d{2})-(\d+(?:\.\d+)?)-([CP])",r["instrument_name"])
        if not match:counts["nonstandard"]+=1;continue
        date,k,cp=match.groups();expiry=datetime.strptime(date,"%d%b%y").replace(tzinfo=timezone.utc,hour=8)
        dte=(int(expiry.timestamp())*1000-r["timestamp"])/86400000
        if not 1<=dte<=30:counts["outside_expiry"]+=1;continue
        idx,px,qty=(Decimal(str(r[f])) for f in ("index_price","price","amount"))
        if not all(v.is_finite() and v>0 for v in (idx,px,qty)) or r["direction"] not in ("buy","sell"):
            counts["unknown_fields"]+=1;continue
        if abs(log(float(Decimal(k)/idx)))>.05:counts["outside_moneyness"]+=1;continue
        names.add(r["instrument_name"]);counts["eligible"]+=1
        value=idx*px*qty;turnover+=value
        net+=value if (cp=="C")==(r["direction"]=="buy") else -value
    if counts["unknown_fields"]:state="unknown"
    elif counts["eligible"]<3 or len(names)<2:state="insufficient"
    elif net==0:state="tie"
    else:state="direction"
    return dict(status=state,side=(1 if net>0 else -1) if state=="direction" else None,
                counts=counts,unique=len(by_id),instruments=len(names),premium_usd=str(turnover),signed_usd=str(net))


def predict(evidence):
    windows={(r["currency"],r["start"],r["end"]):r for r in evidence["windows"]}
    out={}
    for key,first in BLOCKS.items():
        events=[]
        for t in clocks(first):
            begin,mid,end=[(t-v)*1000 for v in (1500,900,300)]
            feat={}
            for s in CODES:
                doc=windows[s,begin,end-1];rows=doc["rows"]
                assert len(rows)==sum(h["count"] for h in doc["headers"] if not h["more"])
                assert all(begin<=r["timestamp"]<end for r in rows)
                feat[s]=[feature(s,lo,hi,rows) for lo,hi in ((begin,mid),(mid,end))]
            all_features=[q for p in feat.values() for q in p];signs={q["side"] for q in all_features}
            if any(q["status"] in ("conflict","unknown") for q in all_features):state="unknown"
            elif None in signs:state="insufficient_or_tie"
            elif len(signs)==1:state="signal"
            else:state="disagree"
            events.append(dict(t=t,status=state,side=next(iter(signs)) if state=="signal" else None,features=feat))
        out[key]=events
    return out


def capture_delta(pred):
    alt_public_capture.CACHE=CACHE
    manifest=json.loads((ROOT/"crosslead_v2_manifest.json").read_bytes())
    products=unpack(ROOT/"shock_recovery_inputs.json.gz")
    pack=dict(protocol=PROTO,products={s:products[s+"_products"] for s in ("demo","production")},blocks={})
    for label,rows in pred.items():
        demo=load(label,manifest)
        days=defaultdict(set)
        for r in rows:
            if r["side"]:days[r["t"]//86400].update(range(r["t"]-60,r["t"]+601,60))
        stamps=set().union(*days.values())
        native={s:[[q[k] for k in KEYS] for z in sorted(stamps) if (q:=demo[s].get(z))] for s in NAMES}
        with ThreadPoolExecutor(5) as pool:
            pages=list(pool.map(source_job,[(s,"1m",d) for d in days.values() for s in NAMES]))
        prod=defaultdict(list)
        for page in pages:prod[page["symbol"]].extend(page.pop("rows"))
        pack["blocks"][label]=dict(demo=native,production=prod,demo_receipts=manifest[label],production_receipts=pages)
    write(MARKET,pack)


def main():
    freeze()
    if "--capture" in sys.argv and not EVIDENCE.exists():capture_options()
    source=unpack(EVIDENCE);assert source["protocol"]==PROTO
    calls=predict(source)
    if "--capture" in sys.argv and not MARKET.exists():capture_delta(calls)
    market=unpack(MARKET);assert market["protocol"]==PROTO
    result={}
    for label,rows in calls.items():
        calls_=[(r["t"],r["side"]) for r in rows if r["side"]]
        q=dict(rows=rows,counts=Counter(r["status"] for r in rows))
        for venue in ("demo","production"):
            q[venue]=evaluate(calls_,tape(market["blocks"][label][venue]),market["products"][venue])
        result[label]=q
        print(label,q["counts"],[(v,q[v]["standalone"]["candidate"],q[v]["paired"]) for v in ("demo","production")],flush=True)
    write(OUTPUT,dict(protocol=PROTO,source=digest(EVIDENCE.read_bytes()),market=digest(MARKET.read_bytes()),blocks=result,orders=0))


if __name__=="__main__":main()
