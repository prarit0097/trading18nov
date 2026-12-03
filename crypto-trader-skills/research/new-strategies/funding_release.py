"""Replay the registered funding-release hypothesis from public, date-bounded inputs."""
import argparse
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal as D
from hashlib import sha256
import gzip
import json
from pathlib import Path
from statistics import median
from urllib.parse import urlencode

from basket_replay import CASH, FEE, DRAG, PRODUCTS, SYMBOLS, plan, reserve
from collect import BASE, utc
from crosslead_v2 import outcomes
from replay import day
from round6_inputs import get
from round7_replay import deserialize, index

ROOT = Path(__file__).resolve().parent
SCRATCH = Path("F:/Trade-research-scratch/funding-release-dec03")
TAPE = ROOT/"funding_release_inputs.json.gz"
OUT = ROOT/"funding_release_results.json"
BARS = ROOT/"delta-basket-repeat.json.gz"
DATES = {"october":"2026-10-01","november":"2026-11-01"}


def slots(start):
    return [start+86400*d+3600*h+300 for d in range(15) for h in (0,8,16)]


def fetch_record(key, url):
    path=SCRATCH/(key+".json")
    if not path.exists():
        raw=get(url)
        json.loads(raw)
        path.write_bytes(raw)
    raw=path.read_bytes()
    return dict(url=url,body_sha256=sha256(raw).hexdigest(),body=raw.decode("utf8"))


def load_rates(blob):
    table={}
    for symbol,rec in blob.items():
        data=json.loads(rec["body"])
        if not isinstance(data,list) or len(data)>=1000 or sha256(rec["body"].encode()).hexdigest()!=rec["body_sha256"]:
            raise ValueError("Funding source incomplete or changed")
        clock=[]
        for item in data:
            rate=D(item["fundingRate"])
            if item["symbol"]!=symbol+"T" or not rate.is_finite():
                raise ValueError("Unexpected Binance funding row")
            clock.append((item["fundingTime"],rate))
        if clock!=sorted(clock) or len(clock)!=len({t for t,r in clock}):
            raise ValueError("Repeated or unordered Binance funding time")
        table[symbol]=clock
    return table


def predict(table,t):
    hour=(t-300)*1000
    surprises={}
    for sym in SYMBOLS:
        rows=[r for r in table[sym] if r[0] < (t*1000)]
        if len(rows)<8 or not hour <= rows[-1][0] < hour+60000:
            return "missing_shared_event",{},{}
        norm=[]
        for (a,_),(b,r) in zip(rows[-8:-1],rows[-7:]):
            span=b-a
            hours=round(span/3600000)
            if not 1<=hours<=24 or abs(span-hours*3600000)>60000:
                return "invalid_interval",{},{}
            norm.append(r*8/hours)
        surprises[sym]=norm[-1]-median(norm[:-1])
    ranked=sorted(SYMBOLS,key=surprises.get)
    if surprises[ranked[-1]]-surprises[ranked[0]]<D(".0001"):
        why="low_dispersion"
    elif surprises[ranked[1]]==surprises[ranked[2]]:
        why="middle_tie"
    else:
        why="signal"
    return why,({s:(1 if s in ranked[2:] else -1) for s in SYMBOLS} if why=="signal" else {}),surprises


def capture():
    SCRATCH.mkdir(exist_ok=True,parents=True)
    records={}
    for month,start in DATES.items():
        left=utc(start)
        def rate(s):
            params=urlencode(dict(symbol=s+"T",startTime=(left-8*86400)*1000,endTime=(left+15*86400)*1000-1,limit=1000))
            return s,fetch_record(f"{month}-{s}-funding","https://fapi.binance.com/fapi/v1/fundingRate?"+params)
        with ThreadPoolExecutor(4) as pool:
            rates=dict(pool.map(rate,SYMBOLS))
        table=load_rates(rates)
        times=[t for t in slots(left) if predict(table,t)[0]=="signal"]
        def candles(pair):
            t,s=pair
            params=urlencode(dict(symbol=s,resolution="1m",start=t-60,end=t+659))
            return f"{t}/{s}",fetch_record(f"{t}-{s.replace(':','_')}",BASE+"?"+params)
        with ThreadPoolExecutor(4) as pool:
            feed=dict(pool.map(candles,[(t,s) for t in times for coin in SYMBOLS for s in (coin,"MARK:"+coin)]))
        records[month]=dict(rates=rates,minutes=feed)
    raw=json.dumps(records,sort_keys=True,separators=(",",":")).encode()
    with TAPE.open("xb") as file:
        file.write(gzip.compress(raw,mtime=0))


def prices(feed,t):
    tape={}
    for coin in SYMBOLS:
        for s in (coin,"MARK:"+coin):
            rec=feed[f"{t}/{s}"]
            if sha256(rec["body"].encode()).hexdigest()!=rec["body_sha256"]:
                raise ValueError("Minute tape hash mismatch")
            obj=json.loads(rec["body"])
            if obj.get("success") is not True:
                raise ValueError("Invalid minute response")
            bars={r["time"]:r for r in obj["result"]}
            if len(bars)!=len(obj["result"]) or any(u%60 or u<t-60 or u>t+600 for u in bars):
                raise ValueError("Unordered window, duplicate or off-grid row")
            tape[s]=bars
    return tape


def mark(tape,t,sides,units):
    costs=gross=D(0)
    for s in SYMBOLS:
        series=tape["MARK:"+s]
        if t not in series or t+600 not in series:
            return None
        a,b=[D(str(series[k]["open"])) for k in (t,t+600)]
        gross+=units[s]*sides[s]*(b-a)
        costs+=units[s]*(a+b)*(FEE+DRAG)
    return float(gross-costs)


def run():
    archive=json.loads(gzip.decompress(TAPE.read_bytes()))
    products=json.loads(PRODUCTS.read_bytes())["products"]
    charts=deserialize(BARS)
    units={s:3*D(products[s]["contract_value"]) for s in SYMBOLS}
    report={}
    for month,start in DATES.items():
        daily=defaultdict(D)
        cash=CASH
        suspended=False
        summaries=Counter()
        rows=[]
        marks=index(charts[month])
        table=load_rates(archive[month]["rates"])
        for t in slots(utc(start)):
            why,sides,surprise=predict(table,t)
            summaries[why]+=1
            if why!="signal":continue
            signs={"candidate":sides,"reverse":{s:-v for s,v in sides.items()},"long":dict.fromkeys(SYMBOLS,1)}
            marks_now={k:mark(marks,t,v,units) for k,v in signs.items()}
            row=dict(t=t,sides=sides,surprise={s:str(x) for s,x in surprise.items()},marks=marks_now,
                     later=mark(marks,t+3600,sides,units))
            rows.append(row)
            tape=prices(archive[month]["minutes"],t)
            prior={s:[tape[s].get(t-60)] for s in SYMBOLS}
            loss=max(D(0),-daily[day(t+19800)])
            if suspended: status="suspended"
            elif any(r[0] is None or r[0]["volume"]<=0 for r in prior.values()): status="inactive_prior"
            elif (initial:=plan(prior,sides,t,products,cash,loss)) is None: status="planning_veto"
            elif any(t not in tape[s] or tape[s][t]["volume"]<=0 for s in SYMBOLS):status="missing_entry"
            elif reserve(initial[0],{s:D(str(tape[s][t]["open"])) for s in SYMBOLS},sides,products,cash,loss) is None:
                status="opening_reserve_veto"
            else:
                model=outcomes(tape,products,t,sides,True)
                row["model"]=model
                if model["net"] is None:
                    suspended=True
                    status="unresolved_exit"
                else:
                    status="settled"
                    for leg in model["legs"].values():
                        amount=D(str(leg["net"]))
                        cash+=amount
                        daily[day(leg["exit_evidence_clock"]+19800)]+=amount
            row["status"]=status
            summaries[status]+=1
        closed=[r["model"] for r in rows if r["status"]=="settled"]
        total=lambda key: sum(x[key] for x in closed) if closed else None
        dates=sorted({day(r["t"]) for r in rows if r["status"]=="settled"})
        info=dict(scheduled=len(slots(utc(start))),counts=dict(summaries),closed=len(closed),wins=sum(x["net"]>0 for x in closed),
                  dates=dates,net=total("net"),stress=total("stress"),gross=total("gross"),fee=total("fee"),drag=total("drag"),signals=rows)
        if len(closed)>=30 and len(dates)>=10 and total("net")>0 and total("stress")>0 and not suspended:
            info["status"]="requires_day_uncertainty_and_unresolved_entry_check"
        else: info["status"]="failed_historical_gate"
        if abs(float(cash-CASH)-(total("net") or 0))>1e-7:
            raise ValueError("Cash did not reconcile with leg results")
        report[month]=info
    return dict(tape_sha256=sha256(TAPE.read_bytes()).hexdigest(),delta_reference_sha256=sha256(BARS.read_bytes()).hexdigest(),
                account_orders=0,account_net=None,blocks=report)


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("action",choices=("capture","score","verify"))
    args=p.parse_args()
    if args.action=="capture":capture()
    else:
        r=run()
        if args.action=="score":OUT.write_text(json.dumps(r,sort_keys=True,allow_nan=False,separators=(",",":"))+"\n",encoding="utf8")
        else:assert r==json.loads(OUT.read_bytes())
        for k,b in r["blocks"].items():print(k,{x:v for x,v in b.items() if x!="signals"})
