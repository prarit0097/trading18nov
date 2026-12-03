"""Bounded public-only Delta India testnet residual observer on Windows."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing, contextmanager
from datetime import datetime, timezone
from hashlib import sha256
from http.client import HTTPException
from math import isfinite
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import urlopen
import argparse
import json
import os
import sqlite3
import time

import residual_newdays as frozen
from replay import valid
from round7_replay import index

ROOT = Path(__file__).resolve().parent
REG = ROOT / "residual_forward_registration.json"
RUN = Path("F:/Trade-research-scratch/residual_forward")
BASE = "https://cdn-ind.testnet.deltaex.org/v2"
STREAMS = (*frozen.ASSETS, *("MARK:" + s for s in frozen.ASSETS))
PHASES = ("decision","entry","exit","closed_bars")
ERRORS = (OSError,HTTPException,ValueError,KeyError,IndexError,TypeError,ArithmeticError)


def utc(text):
    return int(datetime.fromisoformat(text).replace(tzinfo=timezone.utc).timestamp())


def digest(data):
    return sha256(data).hexdigest()


def filehash(p):
    return digest(p.read_bytes().replace(b"\r\n",b"\n"))


def schedule():
    return [t for t in range(utc("2026-12-03T01:05:00"),utc("2026-12-05T00:00:00"),300)
            if t%3600 in (300,1200,2100)]


def registration():
    pins=json.loads(frozen.REGISTERED.read_bytes())["hashes"]
    deps = [ROOT/n for n in ("residual_newdays.py","residual_newdays_protocol.md","round7_replay.py","next_regime.py","basket_replay.py","replay.py","collect.py")]
    deps += [frozen.engine.PRODUCTS,frozen.engine.PROJECT/"crypto_skills/delta_plan.py"]
    for p in deps:
        if digest(p.read_bytes())!=pins[p.name]:
            raise ValueError("Frozen dependency changed: "+p.name)
    return dict(clocks=schedule(),protocol=filehash(ROOT/"residual_forward_protocol.md"),worker=filehash(Path(__file__)),
                frozen_hashes={p.name:pins[p.name] for p in deps},source=BASE)


def register():
    spec=registration()
    if REG.exists():
        assert json.loads(REG.read_bytes())["spec"]==spec
        return
    now=time.time()
    if now>=spec["clocks"][0]:
        raise ValueError("First slot already started")
    with REG.open("x",encoding="utf8",newline="\n") as f:
        f.write(json.dumps(dict(registered_at=now,spec=spec),indent=2)+"\n")


def request(path, **params):
    if path not in {"/history/candles",*("/l2orderbook/"+s for s in frozen.ASSETS),*("/tickers/"+s for s in frozen.ASSETS)}:
        raise ValueError("Unexpected public route")
    url=BASE+path+("?"+urlencode(params) if params else "")
    start=time.time()
    with urlopen(url,timeout=4) as f:
        data=f.read()
    received=time.time()
    reply=json.loads(data)
    if reply.get("success") is not True:
        raise ValueError("Exchange returned unsuccessful response")
    return dict(requested=start,received=received,body_sha256=digest(data),url=url),reply["result"]


def candles(symbol,start,end):
    rc,rows=request("/history/candles",symbol=symbol,resolution="5m",start=start,end=end-1)
    rc["bars"]=[]
    seen=set()
    for r in rows:
        t=r["time"]
        if not isinstance(t,int) or not start<=t<end or t%300 or t in seen:
            raise ValueError("Out-of-window, duplicate or invalid candle timestamp")
        volume=(r.get("volume") or 0) if symbol.startswith("MARK:") else r["volume"]
        bar={k:float(r[k]) for k in ("open","high","low","close")}
        bar.update(time=t,volume=float(volume))
        if not valid(bar):
            raise ValueError("Invalid candle values")
        seen.add(t);rc["bars"].append(bar)
    return rc


def price(kind,s):
    if kind=="book":
        rc,r=request("/l2orderbook/"+s,depth=1)
        b,a=r["buy"][0],r["sell"][0]
        rc.update(symbol=r["symbol"],updated_at=int(r["last_updated_at"])/1e6,bid=float(b["price"]),ask=float(a["price"]),
                  bid_size=float(b["size"]),ask_size=float(a["size"]))
    else:
        rc,r=request("/tickers/"+s)
        rc.update(symbol=r["symbol"],updated_at=int(r["timestamp"])/1e6,mark=float(r["mark_price"]))
    return rc


def gather(jobs):
    values,errors={},{}
    with ThreadPoolExecutor(max_workers=8) as pool:
        futures={k:pool.submit(fn,*args) for k,(fn,args) in jobs.items()}
        for k,v in futures.items():
            try:
                values[k]=v.result()
            except ERRORS as exc:
                errors[k]=type(exc).__name__+": "+str(exc)
    return values,errors


def timely(receipts,start,end,finish):
    return start<=finish<=end and all(start<=r["requested"]<=r["received"]<=finish for r in receipts.values())


def process(slot,phase,due,deadline):
    if phase in ("decision","closed_bars"):
        begin,end=(slot-3900,slot) if phase=="decision" else (slot,slot+900)
        data,errors=gather({s:(candles,(s,begin,end)) for s in STREAMS})
    else:
        data,errors=gather({k+"/"+s:(price,(k,s)) for s in frozen.ASSETS for k in ("book","mark")})
    now=time.time()
    out=dict(receipts=data,errors=errors,finished=now,status="observed")
    if not timely(data,due,deadline,now):
        out["status"]="late"
    elif errors or len(data)!=8:
        out["status"]="incomplete_response"
    elif phase=="decision":
        tapes=index({s:r["bars"] for s,r in data.items()})
        products=json.loads(frozen.engine.PRODUCTS.read_bytes())["products"]
        label,proposal=frozen.propose(tapes,slot,products)
        out["status"]=label
        if proposal is not None:
            out["directions"]=proposal[0]
    elif phase=="closed_bars":
        if any({r["time"] for r in z["bars"]}!=set(range(slot,slot+900,300)) for z in data.values()):
            out["status"]="missing_closed_bars"
    else:
        bad=[]
        for s in frozen.ASSETS:
            b,m=[data[k+"/"+s] for k in ("book","mark")]
            values=[b[k] for k in ("ask","bid","ask_size","bid_size")]+[m["mark"]]
            if (any(q["symbol"]!=s or not 0<=now-q["received"]<=3 or not 0<=now-q["updated_at"]<=3
                    or q["updated_at"]>q["received"] for q in (m,b)) or not all(map(isfinite,values)) or
                    not 0<b["bid"]<b["ask"] or min(b["bid_size"],b["ask_size"])<3 or m["mark"]<=0):
                bad.append(s)
        if bad:
            out.update(status="stale_or_unusable_price",symbols=bad)
    return out


def tasks(slots,done):
    for t in slots:
        dec=done.get((t,"decision"))
        if dec is None:
            yield t+1,t+30,t,"decision",None
            continue
        signal=dec["status"]=="signal"
        if (t,"entry") not in done:
            yield dec["finished"],t+55,t,"entry",None if signal else "no_on_time_signal"
        ent=done.get((t,"entry"))
        if ent and (t,"exit") not in done:
            observed=ent["status"]=="observed"
            due=ent["finished"]+600 if observed else ent["finished"]
            yield due,due+5,t,"exit",None if observed else "no_usable_entry"
        if (t,"closed_bars") not in done:
            yield t+905 if signal else dec["finished"],t+935,t,"closed_bars",None if signal else "no_on_time_signal"


@contextmanager
def lockfile():
    import msvcrt
    RUN.mkdir(parents=True,exist_ok=True)
    with (RUN/"observer.lock").open("a+b") as f:
        f.seek(0)
        if not f.read(1):
            f.write(b"0");f.flush()
        f.seek(0);msvcrt.locking(f.fileno(),msvcrt.LK_NBLCK,1)
        try:
            yield
        finally:
            f.seek(0);msvcrt.locking(f.fileno(),msvcrt.LK_UNLCK,1)


def save(db,t,phase,payload):
    db.execute("INSERT OR REPLACE INTO receipt VALUES(?,?,?)",(t,phase,json.dumps(payload,separators=(",",":"),allow_nan=False)))
    db.commit()


def restore(db):
    done={}
    for t,p,raw in db.execute("SELECT slot,phase,payload FROM receipt").fetchall():
        row=json.loads(raw)
        if row["status"]=="in_progress":
            row=dict(status="interrupted",finished=time.time())
            save(db,t,p,row)
        done[t,p]=dict(status=row["status"],finished=row["finished"])
    return done


def worker():
    spec=json.loads(REG.read_bytes())["spec"]
    if spec!=registration():
        raise ValueError("Registration mismatch")
    sig=filehash(REG)
    with lockfile(),closing(sqlite3.connect(RUN/"receipts.sqlite")) as db:
        db.execute("CREATE TABLE IF NOT EXISTS receipt(slot INTEGER, phase TEXT, payload TEXT, PRIMARY KEY(slot,phase))")
        db.execute("CREATE TABLE IF NOT EXISTS registration(hash TEXT PRIMARY KEY)")
        db.execute("INSERT OR IGNORE INTO registration VALUES(?)",(sig,));db.commit()
        if db.execute("SELECT hash FROM registration").fetchall()!=[(sig,)]:
            raise ValueError("Existing receipts belong to another registration")
        done=restore(db)
        last=0
        while True:
            task=min(tasks(spec["clocks"],done),default=None)
            now=time.time()
            if task is None or now-last>=20:
                state=dict(pid=os.getpid(),updated=now,registration=sig,phases_completed=len(done),
                           next_phase=None if task is None else [task[2],task[3],task[0]],
                           terminal=task is None,orders=0)
                tmp=RUN/"status.tmp";tmp.write_text(json.dumps(state),encoding="utf8");os.replace(tmp,RUN/"status.json")
                last=now
            if task is None:
                return
            due,deadline,t,p,skip=task
            if now<due:
                time.sleep(min(10,due-now));continue
            if skip or now>deadline:
                result=dict(status=skip or "missed_wall_clock",finished=now)
            else:
                save(db,t,p,dict(status="in_progress",finished=now))
                try:
                    result=process(t,p,due,deadline)
                except ERRORS as exc:
                    result=dict(status="invalid_data",error=str(exc),finished=time.time())
            save(db,t,p,result)
            done[t,p]=dict(status=result["status"],finished=result["finished"])
            last=0


if __name__=="__main__":
    cli=argparse.ArgumentParser();cli.add_argument("action",choices=("register","run"))
    if cli.parse_args().action=="register":
        register()
    else:
        worker()
