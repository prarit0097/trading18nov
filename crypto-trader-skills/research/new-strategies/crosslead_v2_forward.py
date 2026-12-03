"""Two bounded public predictions; persist inputs before the clock and finalize separately."""
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import argparse
import json
import time

from crosslead_v2 import predict, outcomes, endpoints
from crosslead_v2_capture import CACHE, ROOT, SYMBOLS, PROTOCOL, external, freeze_ok, utc, fetch
from basket_replay import PRODUCTS
from forward_scan import public_result
from round2_forward import quote

SLOTS=[utc("2026-12-03")+3*3600+m*60 for m in (20,35)]
DIRECTORY=CACHE/"blind"


def wait(t):
    while (remaining:=t-time.time())>0:
        time.sleep(min(30,remaining))


def seal(path,data):
    if path.exists(): return
    raw=json.dumps(data,sort_keys=True,allow_nan=False,separators=(",",":")).encode()
    tmp=path.with_suffix(".tmp")
    tmp.write_bytes(raw);tmp.replace(path)


def observe(t):
    path=DIRECTORY/f"{t}-prediction.json"
    if path.exists(): return
    wait(t-40)
    if time.time()>=t:
        seal(path,dict(t=t,status="missed_prefetch"));return
    def capture(sym):
        a=time.time()
        records=external(sym,t-2160,t-60)
        return sym,dict(request=a,receipt=time.time(),records=records)
    try:
        with ThreadPoolExecutor(max_workers=4) as pool: evidence=dict(pool.map(capture,SYMBOLS))
        sides,features,why=predict({s:{r[0]:r for r in v["records"]} for s,v in evidence.items()},t)
        finished=time.time()
        status=why if finished<t and all(t-60<=v["request"]<=v["receipt"]<=finished for v in evidence.values()) else "late_receipt"
        seal(path,dict(t=t,status=status,completed=finished,sides=sides if status=="signal" else None,
                       features=features,sources=evidence,orders=0))
    except (OSError,ValueError,KeyError,IndexError,TypeError) as e:
        seal(path,dict(t=t,status="external_data_error",kind=type(e).__name__,orders=0))


def books(t,phase,clock):
    path=DIRECTORY/f"{t}-{phase}.json"
    if path.exists(): return
    wait(clock)
    if time.time()>clock+3:
        seal(path,dict(t=t,phase=phase,status="missed_book"));return
    def capture(s):
        try: return s,quote(s,public_result,time.time)
        except (OSError,ValueError,KeyError,IndexError,TypeError) as e: return s,dict(error=type(e).__name__)
    with ThreadPoolExecutor(max_workers=4) as pool: data=dict(pool.map(capture,SYMBOLS))
    now=time.time()
    full=all("error" not in v and clock<=v["received_at"]<=now<=clock+3 and
             0<=now-v["exchange_at"]<=3 and v["exchange_at"]<=v["received_at"] and
             v["bid"]<v["ask"] and min(v["bid_contracts"],v["ask_contracts"])>=3 for v in data.values())
    seal(path,dict(t=t,phase=phase,status="captured",asof=now,four_fresh_deep=full,books=data))


def minute_sensitivity(t):
    path=DIRECTORY/f"{t}-settlement.json"
    if path.exists(): return
    pred=json.loads((DIRECTORY/f"{t}-prediction.json").read_bytes())
    if pred["status"]!="signal":
        seal(path,dict(t=t,status=pred["status"],modeled_net=None,orders=0));return
    wait(t+665)
    syms=[p+s for p in ("","MARK:") for s in SYMBOLS]
    def tape(s):
        _,rows=fetch((s,t,t+660))
        return s,{r[0]:dict(zip(("time","open","high","low","close","volume"),r)) for r in rows}
    try:
        with ThreadPoolExecutor(max_workers=4) as pool: bars=dict(pool.map(tape,syms))
        products=json.loads(PRODUCTS.read_bytes())["products"]
        sides=pred["sides"]
        v=outcomes(bars,products,t,sides,True)
        seal(path,dict(t=t,status="conditional_bar_sensitivity",conditional=v,marks=endpoints(bars,products,t,sides),
                       exposure_or_cash_confirmed=False,orders=0))
    except (OSError,ValueError,KeyError,IndexError,TypeError) as e:
        seal(path,dict(t=t,status="settlement_data_error",kind=type(e).__name__,orders=0))


def summary():
    checkpoints=[]
    for t in SLOTS:
        row={"t":t}
        for phase in ("prediction","entry","deadline","settlement"):
            path=DIRECTORY/f"{t}-{phase}.json"
            if path.exists():
                raw=path.read_bytes();data=json.loads(raw)
                row[phase]=dict(sha256=sha256(raw).hexdigest(),**{k:v for k,v in data.items()
                    if k not in ("books","sources","features")})
            else: row[phase]=None
        checkpoints.append(row)
    return dict(protocol_sha256=PROTOCOL,asof=time.time(),clocks=checkpoints,orders=0,account_net=None)


def run():
    DIRECTORY.mkdir(exist_ok=True,parents=True); freeze_ok()
    seal(DIRECTORY/"registration.json",dict(created=time.time(),protocol=PROTOCOL,slots=SLOTS,
        code={p:sha256((ROOT/p).read_bytes().replace(b"\r\n",b"\n")).hexdigest() for p in
              ("crosslead_v2.py","crosslead_v2_capture.py","crosslead_v2_forward.py")}))
    for t in SLOTS:
        observe(t);books(t,"entry",t);books(t,"deadline",t+600);minute_sensitivity(t)


if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("action",choices=("run","summary"));a=p.parse_args()
    if a.action=="run": run()
    else: print(json.dumps(summary(),indent=2))
