"""Bounded after-close public bar audit of the two already registered December 4 clocks."""
from collections import defaultdict
from hashlib import sha256
from pathlib import Path
from urllib.parse import urlencode
import argparse,json,time

from openlot_802_capture import ROOT,BASE,CACHE,NAMES,REG,utc,get
from openlot_802_transfer import signed_rsi,trial,CASH,D

SLOTS=(utc("2026-12-04")+300,utc("2026-12-04")+8*3600+1200)
PIN="fe8ca2950675b742e74622c041b628482cb5a985706067e3b6854ef537345b79"

def study(t,now):
    assert sha256(REG.read_bytes().replace(b"\r\n",b"\n")).hexdigest()==PIN
    if t not in SLOTS:raise ValueError("Outside registered follow-up")
    if now<t+660:return dict(slot=t,status="scheduled",earliest_audit=t+660)
    path=ROOT/f"openlot_802_future_{t}.json"
    if path.exists():return json.loads(path.read_bytes())
    CACHE.mkdir(exist_ok=True,parents=True)
    receipts=[];series=defaultdict(dict);meta=defaultdict(dict)
    def fetch(v,route,**params):
        url=BASE[v]+route+("?"+urlencode(params) if params else "")
        raw,h=get(url);receipts.append(dict(url=url,hash=h,received=time.time(),count=None if raw is None else len(raw)))
        if raw is None:raise ValueError("Official data receipt unavailable")
        return raw
    day=(t//86400)*86400;end=t-300;eligible=[]
    for s in NAMES:
        rows=fetch("production","history/candles",symbol=s,resolution="5m",start=day-172800,end=end-1)
        src={r["time"]:r for r in rows};assert len(src)==len(rows)
        state=signed_rsi(src,day,end).get(end)
        if state and state[0] and 0<=end-state[1]<=86400:eligible.append((s,*state))
    eligible.sort(key=lambda x:(-x[2],x[0]));chosen=eligible[:4]
    result=dict(slot=t,protocol=PIN,status="no_signal",receipts=receipts,actual_orders=0,account_pnl=None,
                timing="public candle reconstruction after deadline, no in-minute evidence")
    if len(chosen)==4 and chosen[0][2]==end:
        e=dict(t=t,sides={s:side for s,side,when,rsi in chosen});result.update(status="signal",proposal=e,standalone={})
        for venue in BASE:
            for s in e["sides"]:
                meta[venue][s]=fetch(venue,"products/"+s)
                for symbol in (s,"MARK:"+s):
                    rows=fetch(venue,"history/candles",symbol=symbol,resolution="1m",start=t-60,end=t+659)
                    series[venue,"1m",symbol]={r["time"]:r for r in rows}
            result["standalone"][venue]={m:trial(e,meta[venue],series,venue,m,CASH,D(0)) for m in ("candidate","all_long","reversed")}
    with path.open("x",encoding="utf8") as f:json.dump(result,f,sort_keys=True,allow_nan=False)
    return result

if __name__=="__main__":
    a=argparse.ArgumentParser();a.add_argument("slot",type=int,choices=SLOTS)
    res=study(a.parse_args().slot,time.time());print(json.dumps({k:v for k,v in res.items() if k not in ("receipts","standalone")}))
