"""Public-only market inputs and exact original broker entries for the census cost forecast."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from hashlib import sha256
from urllib.parse import urlencode
from urllib.request import urlopen
from collections import defaultdict
import json,gzip,time,subprocess
from openlot_census_source import aggregate,PERIODS,SYMS
from openlot_802_capture import NAMES,BASE,utc
from openlot_replay import HERE,DEFAULT,prepare_code,public_text,catalogue
import sys
sys.path.insert(0,str(DEFAULT/"site"))
from openlot_census import configs
R=Path("F:/Trade-research-scratch/census-forecast")
CENSUS=DEFAULT.parent/"openlot-census"
DAY=utc("2026-12-03")
HIST=DAY+18*3600
FUTURE=(DAY+19*3600+1200,DAY+19*3600+2100,DAY+20*3600+300)
def h(raw):return sha256(raw).hexdigest()
def save(p,d):
    if p.exists():
        assert json.loads(gzip.decompress(p.read_bytes()) if p.suffix==".gz" else p.read_bytes())==d
        return
    raw=json.dumps(d,sort_keys=True,separators=(",",":"),allow_nan=False).encode()
    with p.open("xb") as f:f.write(gzip.compress(raw,mtime=0) if p.suffix==".gz" else raw)
def read(p):return json.loads(gzip.decompress(p.read_bytes()) if p.suffix==".gz" else p.read_bytes())
def fetch(job):
    venue,s,res,a,b=job;url=BASE[venue]+"history/candles?"+urlencode(dict(symbol=s,resolution=res,start=a,end=b-1))
    p=R/(h(url.encode())+".gz")
    for attempt in range(3):
        try:
            if p.exists():raw=gzip.decompress(p.read_bytes())
            else:
                with urlopen(url,timeout=12) as resp:raw=resp.read()
            j=json.loads(raw);assert j["success"]
            if not p.exists():p.write_bytes(gzip.compress(raw,mtime=0))
            arr={x["time"]:x for x in j["result"]};assert len(arr)==len(j["result"]) and all(a<=t<b for t in arr)
            return job,dict(url=url,hash=h(raw),count=len(arr)),arr
        except (OSError,ValueError,AssertionError) as error:
            if attempt==2:return job,dict(url=url,error=type(error).__name__),{}
            time.sleep(.5)
def panel(jobs):
    R.mkdir(parents=True,exist_ok=True);tabs=defaultdict(dict);receipts=[]
    with ThreadPoolExecutor(6) as pool:
        for (v,s,r,a,b),receipt,table in pool.map(fetch,jobs):
            tabs[v,r,s].update(table);receipts.append(receipt)
    return tabs,receipts
def sliced(v,s,r,a,b):
    return [(v,s,r,t,min(t+86400,b)) for t in range(a,b,86400)]
def anchors(end):
    data,receipts=panel([j for s in SYMS for j in sliced("demo",s,"5m",DAY-7*86400,end)])
    outdir=R/str(end);outdir.mkdir(exist_ok=True)
    broker=CENSUS/"worker.mjs";engine=DEFAULT/"node_modules/pinets/dist/pinets.min.es.js"
    archived=read(HERE/"openlot_census_entries.json.gz")
    assert h(broker.read_bytes())==archived["observer"] and h(engine.read_bytes())==archived["engine"]
    output=[]
    catalog=catalogue()
    for n in (15,30,60):
        end_aligned=end//(n*60)*n*60
        candles=outdir/f"{n}-candles.json";jobs=CENSUS/f"Delta{n}-jobs.json";src=json.loads(jobs.read_bytes())
        verified=read(HERE/"openlot_traces.json.gz")["traces"]
        for x in src:
            orig=verified[str(x["id"])]["results"][0]
            assert x["hash"]==orig["source_sha256"]
            reference,kind=catalog[x["id"],"BTCUSD","Reference"]
            assert x["code"]==prepare_code(public_text(DEFAULT,reference),reference,kind)
        inputs={s:aggregate(data["demo","5m",s],DAY-7*86400,end_aligned,n*60) for s in SYMS}
        candles.write_text(json.dumps(dict(period=inputs)),encoding="utf8")
        out=outdir/f"{n}-out.jsonl"
        args=["node","--permission","--allow-worker","--allow-fs-read="+str(R),"--allow-fs-read="+str(CENSUS),"--allow-fs-read="+str(DEFAULT/"node_modules"),str(broker),str(jobs),str(candles),str(engine),"3"]
        with out.open("w",encoding="utf8") as fp:subprocess.run(args,stdout=fp,stderr=subprocess.DEVNULL,check=True)
        output.extend(json.loads(line) for line in out.read_bytes().splitlines())
    assert set(r["id"] for r in output)==set(configs())-{5233}
    return output,receipts
def proposals(t,record,period,catalogue):
    by={s:{} for s in SYMS};bad=[]
    for r in record:
        cfg=catalogue[r["id"]]
        if r["id"]==5233:continue
        for a in sorted(cfg["assets"]):
            selected=[q for q in r.get("results",[]) if q["s"]==a and q["period"]==period]
            if len(selected)!=1 or "error" in selected[0]:bad.append([r["id"],a]);continue
            stream=selected[0]["entries"];arr=defaultdict(set)
            for stamp,side in stream:
                close=stamp//1000+60*cfg["minutes"]
                if t-1200<close<=t-300:arr[close].add(side)
            if arr:
                latest=arr[max(arr)]
                if len(latest)==1:by[a][str(r["id"])]=next(iter(latest))
    sums=[sum(x.values()) for x in by.values()];members=set(by[SYMS[0]])|set(by[SYMS[1]])
    sign=1 if min(sums)>0 else -1 if max(sums)<0 else 0
    return dict(t=t,by=by,members=len(members),missing=bad,sign=sign if not bad and len(members)>=2 else 0)
def plansource(end,times):
    record,receipt=anchors(end);c=configs()
    return [proposals(t,record,"period",c) for t in times],receipt
