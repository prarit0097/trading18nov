"""Two pre-registered public-only forward decisions and the matching ten-minute outcomes."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime,timezone
from hashlib import sha256
from pathlib import Path
from time import time,sleep
from urllib.parse import urlencode
from urllib.request import Request,urlopen
import gzip,json,sys

from aligned_pair_capture import probe,stamp,wait_until
from aligned_pair_checks import provider_bounds
from market_runs import OUT,PIN,REG,ROOT,SYMBOLS,account_rows,decision,empty_accounts,filehash,labels,markout,source
from mark_frontier_forward import persist
from seasonal_room import save

BASE="https://cdn-ind.testnet.deltaex.org/v2/history/candles"
SLOTS=tuple(int(datetime(2026,12,3,19,m,tzinfo=timezone.utc).timestamp()) for m in (15,35))
FOLDER=Path("F:/Trade-research-scratch/market-runs-dec03")
def read(path):return json.loads(path.read_bytes())
def bank():return json.loads(gzip.decompress(OUT.read_bytes()))["final_day_bank"]


def get(symbol,start,end):
    url=BASE+"?"+urlencode(dict(symbol=symbol,resolution="5m",start=start,end=end))
    begin=stamp()
    try:
        with urlopen(Request(url,headers={"User-Agent":"market-runs-public-research/1"}),timeout=7) as reply:
            raw=reply.read()
        doc=json.loads(raw);assert doc["success"] is True
        unique={k["time"]:k for k in doc["result"] if start<=k["time"]<=end}
        digest=sha256(raw).hexdigest()
        scratch=FOLDER/"raw";scratch.mkdir(parents=True,exist_ok=True)
        target=scratch/(digest+".gz")
        try:
            with target.open("xb") as f:f.write(gzip.compress(raw,mtime=0))
        except FileExistsError:
            pass
        return dict(symbol=symbol,url=url,start=begin,finish=stamp(),http_sha256=digest,rows=list(unique.values()))
    except Exception as e:
        return dict(symbol=symbol,url=url,start=begin,finish=stamp(),error=type(e).__name__,rows=[])


def gather(names,start,end):
    with ThreadPoolExecutor(4) as executor:return list(executor.map(lambda s:get(s,start,end),names))


def tapes(pages):
    m={s:{} for s in (*SYMBOLS,*["MARK:"+s for s in SYMBOLS])}
    for page in pages:
        for r in page["rows"]:
            assert r["time"]%300==0
            m[page["symbol"]][r["time"]]=dict(r,volume=r.get("volume") or 0)
    return m


def observe(t,resumed=False):
    assert t in SLOTS and filehash(REG)==PIN and time()<t-110
    f=FOLDER/str(t);f.mkdir(parents=True,exist_ok=True)
    if resumed:
        reg=read(f/"registration.json")
        assert reg["slot"]==t and reg["protocol"]==PIN and reg["registered"][0]<(t-110)*10**9
        assert not (f/"probe.json").exists() and not (f/"decision.json").exists()
        persist(f/"pre_capture_restart.json",dict(started=stamp(),reason="retain_exact_http_bytes",code_sha256=sha256(Path(__file__).read_bytes()).hexdigest()))
    else:
        reg=dict(protocol=PIN,slot=t,registered=stamp(),history_sha256=sha256(OUT.read_bytes()).hexdigest())
        persist(f/"registration.json",reg)
    wait_until(t-110);p=probe();persist(f/"probe.json",p)
    fitted=bank();wait_until(t-105)
    tries=[]
    while True:
        inputs=gather(tuple("MARK:"+s for s in SYMBOLS),t-7800,t-600)
        state=tapes(inputs);rule=decision(t,state,fitted)
        tries.append(dict(began=min(x["start"][0] for x in inputs),ended=max(x["finish"][0] for x in inputs),
                          counts=[len(x["rows"]) for x in inputs],errors=[x.get("error") for x in inputs]))
        if rule["stage"]!="missing_marks" or time()>=t-18:break
        sleep(min(8,max(0,t-18-time())))
    proof=dict(rule=rule,pages=inputs,attempts=tries,probe=p,reg=reg)
    persist(f/"decision.json",proof);s=stamp();persist(f/"decision_seal.json",dict(saved=s,sha256=sha256((f/"decision.json").read_bytes()).hexdigest()))
    wait_until(t+902)
    pages=gather(tuple(SYMBOLS)+tuple("MARK:"+x for x in SYMBOLS),t-300,t+600)
    persist(f/"outcome.json",dict(pages=pages))


def replay(t):
    assert t in SLOTS and filehash(REG)==PIN
    f=FOLDER/str(t);reg=read(f/"registration.json");w=read(f/"decision.json");seal=read(f/"decision_seal.json")
    assert reg==w["reg"] and reg["registered"][0]<(t-110)*10**9
    assert reg["history_sha256"]==sha256(OUT.read_bytes()).hexdigest()
    assert seal["sha256"]==sha256((f/"decision.json").read_bytes()).hexdigest()
    rule=decision(t,tapes(w["pages"]),bank()); assert rule==w["rule"]
    try:
        _,hi=provider_bounds(w["probe"],reg["registered"],t,True)
        timely=(seal["saved"][0]/1e9+float(hi)/1000<t and
                abs((seal["saved"][0]-reg["registered"][0])-(seal["saved"][1]-reg["registered"][1]))<=10**7)
    except (KeyError,AssertionError,ValueError):timely=False
    if not (f/"outcome.json").exists():return dict(rule=rule,timely=timely)
    endpoint=read(f/"outcome.json")["pages"];assert min(x["start"][0] for x in endpoint)>=(t+900)*10**9
    market=tapes(endpoint);px=labels(t,market)
    diag=markout(px,rule["side"]) if px and "side" in rule and timely else None
    arms=account_rows(t,market,source("shock_recovery_inputs.json.gz")["demo_products"],rule["side"],empty_accounts())[0] if timely and rule["admission"]=="signal" else None
    result=dict(slot=t,protocol=PIN,timely=timely,rules=rule,markout=diag,protected=arms,received_after_deadline=bool(px),orders=0,
                witness=w,seal=seal,endpoint=endpoint)
    save(ROOT/f"market_runs_forward_{t}.json.gz",result)
    print(t,timely,rule["stage"],rule["admission"],"endpoint",bool(px),"protected",arms)
    return result


if __name__=="__main__":
    t=int(sys.argv[1])
    if "--replay" in sys.argv:replay(t)
    else:observe(t,"--resume-registration" in sys.argv)
