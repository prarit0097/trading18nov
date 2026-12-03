"""Verify registered public decisions and report executable endpoint observations."""
from decimal import Decimal
from hashlib import sha256
from pathlib import Path
import gzip
import json
import sys
import time

from basket_replay import CASH, DRAG, FEE, PRODUCTS, SYMBOLS, reserve
from crosslead_v2_forward import DIRECTORY, SLOTS
from family_transfer import RAW, ROOT, PROTOCOL, candle_maps, check_freeze, decision, halves


def receipt(path):
    if not path.exists():
        return None,None
    blob=path.read_bytes()
    return json.loads(blob),sha256(blob).hexdigest()


def inspect_clock(t,products):
    pred,digest=receipt(RAW/"blind"/f"{t}.json")
    result=dict(t=t,prediction=None,entry=None,deadline=None,orders=0,endpoint=None)
    if pred is None:
        result["outcome"]="awaiting_prediction" if time.time()<t else "missing_prediction"
        return result
    result["prediction"]={"sha256":digest,"status":pred["status"]}
    if pred.get("source"):
        assert pred["t"]==t and set(pred["source"])=={"MARK:"+s for s in SYMBOLS}
        tapes={}
        timings={}
        for s,v in pred["source"].items():
            assert all(t-8*3600<=r[0]<t-60 and r[0]%60==0 for r in v["rows"])
            timings[s]=(v["request"],v["receipt"])
            tapes[s]=v["rows"]
        tapes=candle_maps(tapes)
        status,sides,features=decision(tapes,halves(tapes),products,t)
        if pred["status"]!="late_prefetch":
            assert all(t-60<=a<=b<=pred["completed"]<t for a,b in timings.values())
            assert status==pred["status"] and sides==pred["sides"] and features==pred["features"]
        result["prediction"].update(completed=pred["completed"],source_timings=timings,features=features,sides=pred["sides"])
    shared={}
    for phase,phase_clock in (("entry",t),("deadline",t+600)):
        packet,ack=receipt(DIRECTORY/f"{t}-{phase}.json")
        if packet is None:continue
        assert packet["t"]==t and packet["phase"]==phase
        info=dict(sha256=ack,status=packet["status"],four_fresh_deep=False)
        if packet.get("books") is not None:
            q=packet["books"]
            assert set(q)==set(SYMBOLS)
            fresh=all("error" not in v and phase_clock<=v["received_at"]<=packet["asof"]<=phase_clock+3
                      and 0<=packet["asof"]-v["exchange_at"]<=3 and v["exchange_at"]<=v["received_at"]
                      and 0<v["bid"]<v["ask"] and min(v["bid_contracts"],v["ask_contracts"])>=3 for v in q.values())
            assert fresh==packet["four_fresh_deep"]
            info.update(four_fresh_deep=fresh,asof=packet["asof"],books=q)
            if fresh:shared[phase]=q
        result[phase]=info
    if pred["status"]!="signal":
        result["outcome"]=pred["status"]
        return result
    result["outcome"]="waiting_or_missing_entry_book" if "entry" not in shared else "waiting_or_missing_deadline_book"
    if set(shared)!={"entry","deadline"}:return result
    sides=pred["sides"]
    prices={s:Decimal(str(shared["entry"][s]["ask" if sides[s]>0 else "bid"])) for s in SYMBOLS}
    entries=[dict(symbol=s,quantity=str(3*Decimal(products[s]["contract_value"])),leverage=5) for s in SYMBOLS]
    budget=reserve(entries,prices,sides,products,CASH,Decimal(0))
    if budget is None:
        result["outcome"]="margin_veto"
        return result
    gross=cost=Decimal(0)
    for s in SYMBOLS:
        price=Decimal(str(shared["deadline"][s]["bid" if sides[s]>0 else "ask"]))
        units=3*Decimal(products[s]["contract_value"])
        gross+=sides[s]*(price-prices[s])*units
        cost+=(price+prices[s])*units*(FEE+DRAG)
    result.update(endpoint=dict(net=float(gross-cost),stress=float(gross-Decimal("1.5")*cost),reserve=budget),
                  outcome="displayed_quote_endpoint_only")
    return result


def summary():
    check_freeze()
    reg=json.loads((ROOT/"family_transfer_forward_registration.json").read_bytes())
    assert reg["slots"]==SLOTS and reg["protocol"]==PROTOCOL and reg["created"]<min(SLOTS)-40
    for f,digest in reg["files"].items():
        assert sha256((ROOT/f).read_bytes().replace(b"\r\n",b"\n")).hexdigest()==digest
    products=json.loads(PRODUCTS.read_bytes())["products"]
    return dict(protocol=PROTOCOL,rows=[inspect_clock(t,products) for t in SLOTS],account_net=None,orders=0)


if __name__=="__main__":
    result=summary()
    if "--publish" in sys.argv:
        if not any(v["prediction"] for v in result["rows"]):
            raise SystemExit("No registered blind decision available yet")
        evidence={}
        for t in SLOTS:
            for path in [RAW/"blind"/f"{t}.json",DIRECTORY/f"{t}-entry.json",DIRECTORY/f"{t}-deadline.json"]:
                if path.exists():evidence[path.name]=path.read_text(encoding="utf8")
        packed=gzip.compress(json.dumps(evidence,sort_keys=True,separators=(",",":")).encode(),mtime=0)
        (ROOT/"family_transfer_forward_evidence.json.gz").write_bytes(packed)
        result["evidence_sha256"]=sha256(packed).hexdigest()
        (ROOT/"family_transfer_forward_results.json").write_text(json.dumps(result,separators=(",",":"),allow_nan=False)+"\n",encoding="utf8")
    print(json.dumps(result,separators=(",",":"),allow_nan=False))
